package com.sst.chainalarm.core

import java.time.LocalDateTime

/** ring: 응답을 기다리는 모든 알람(이전에 울리고 응답 없는 것 포함), missed: 놓친 알람. */
data class Collected(val ring: List<Ring>, val missed: List<Ring>)

/** 스케줄러 엔진(Android 의존성 없음). 호출하는 쪽(Repo)이 동기화한다. */
class Engine(private val store: Store, private val clock: () -> LocalDateTime = { LocalDateTime.now() }) {
    companion object {
        /** 이보다 오래 지난 알람은 울리지 않고 "놓친 알람"으로 처리. */
        const val MISSED_AFTER_SEC = 120L
        const val LOOKAHEAD_DAYS = 8L
        /** 이보다 오래 응답이 없는 대기 알람은 "놓친 알람"으로 옮긴다(예: 울리는 중 전원이 꺼진 경우). */
        const val PENDING_MAX_AGE_SEC = 12 * 3600L
    }

    private fun base(id: String): LocalDateTime? = store.state.bases[id]?.let { fromEpoch(it) }

    private fun finishEnded(now: LocalDateTime): Boolean {
        var changed = false
        store.templates.toList().forEach { t ->
            if (t.enabled && usesBase(t)) {
                val b = base(t.id)
                if (b == null || !chainEnd(t, b).isAfter(now)) {
                    store.replace(t.copy(enabled = false))
                    store.state.bases.remove(t.id)
                    changed = true
                }
            }
        }
        return changed
    }

    /** 지난 실행 이후 울려야 할 알람을 모은다(최근 것은 ring, 오래된 것은 missed). */
    fun collect(): Collected {
        val now = clock()
        val start = store.state.lastSeen?.let { fromEpoch(it) } ?: now
        val rings = mutableListOf<Ring>()
        if (start.isBefore(now)) store.templates.forEach { rings += ringsBetween(it, base(it.id), start, now) }
        val nowSec = epoch(now)
        val (due, keep) = store.state.snoozes.partition { it.due <= nowSec }
        store.state.snoozes.clear()
        store.state.snoozes.addAll(keep)
        due.filter { store.get(it.templateId) != null }.forEach { rings += Ring(fromEpoch(it.due), it.templateId, it.index) }
        rings.sortWith(compareBy({ it.time }, { it.index }))
        val changed = finishEnded(now)
        store.state.lastSeen = nowSec
        val cutoff = now.minusSeconds(MISSED_AFTER_SEC)
        val (missed, fresh) = rings.partition { it.time.isBefore(cutoff) }
        val pend = store.state.pending
        fresh.forEach { r -> if (pend.none { it.matches(r) }) pend.add(PendingRing(r.templateId, r.index, epoch(r.time))) }
        val staleCutoff = epoch(now) - PENDING_MAX_AGE_SEC
        val stale = pend.filter { it.time < staleCutoff || store.get(it.templateId) == null }
        pend.removeAll(stale)
        store.save(data = changed)
        return Collected(pending(), missed + stale.filter { store.get(it.templateId) != null }.map { it.toRing() })
    }

    /** 응답을 기다리는 알람(울린 순서). */
    fun pending(): List<Ring> = store.state.pending.sortedBy { it.time }.map { it.toRing() }

    // 서머타임이 끝나 같은 시각이 두 번 있는 경우 epoch(r.time)이 다른 쪽을 가리킬 수 있어 로컬 시각으로도 비교한다
    private fun PendingRing.matches(r: Ring) = templateId == r.templateId && index == r.index &&
        (Math.abs(time - epoch(r.time)) < 0.5 || fromEpoch(time) == r.time)
    private fun PendingRing.toRing() = Ring(fromEpoch(time), templateId, index)

    /** 대기 목록에서 해당 알람을 뺀다. 없으면 false(이미 처리됨). */
    private fun take(ring: Ring): Boolean = store.state.pending.removeAll { it.matches(ring) }

    fun nextRingTime(): LocalDateTime? {
        val now = clock()
        val cands = mutableListOf<LocalDateTime>()
        for (t in store.templates) {
            val end = now.plusDays(LOOKAHEAD_DAYS).plusSeconds(chainLength(t).toLong())
            ringsBetween(t, base(t.id), now, end).firstOrNull()?.let { cands.add(it.time) }
        }
        store.state.snoozes.forEach { cands.add(fromEpoch(it.due)) }
        return cands.minOrNull()
    }

    fun setEnabled(id: String, on: Boolean) {
        val t = store.get(id) ?: return
        val now = clock()
        store.replace(t.copy(enabled = on))
        if (on && usesBase(t)) {
            val b = if (t.type == "dynamic_chain") now else firstOccurrenceAfter(t.anchor!!, now)
            store.state.bases[id] = epoch(b)
        } else if (on) {
            // 반복 알람: 켠 시각을 기록해 이미 시작된 회차의 남은 체인은 울리지 않게 한다
            store.state.bases[id] = epoch(now)
        } else {
            store.state.bases.remove(id)
        }
        if (!on) {
            store.state.snoozes.removeAll { it.templateId == id }
            store.state.pending.removeAll { it.templateId == id }
        }
        store.save()
    }

    fun snooze(ring: Ring, seconds: Int) {
        require(seconds in SNOOZE_MIN_SEC..SNOOZE_MAX_SEC) { SNOOZE_ERROR }
        if (!take(ring)) return // 이미 처리했거나 템플릿을 꺼서 대기 목록에 없음
        val now = clock()
        store.state.snoozes.add(Snooze(ring.templateId, ring.index, epoch(now.plusSeconds(seconds.toLong()))))
        store.addLog(ring.templateId, ring.index, "snooze", epoch(now))
        store.save(data = false)
    }

    fun complete(ring: Ring) {
        if (!take(ring)) return
        store.addLog(ring.templateId, ring.index, "done", epoch(clock()))
        store.save(data = false)
    }
}
