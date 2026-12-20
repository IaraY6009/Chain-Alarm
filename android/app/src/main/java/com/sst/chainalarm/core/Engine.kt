package com.sst.chainalarm.core

import java.time.LocalDateTime

data class Collected(val ring: List<Ring>, val missed: List<Ring>)

/** 스케줄러 엔진(Android 의존성 없음). 호출하는 쪽(Repo)이 동기화한다. */
class Engine(private val store: Store, private val clock: () -> LocalDateTime = { LocalDateTime.now() }) {
    companion object {
        /** 이보다 오래 지난 알람은 울리지 않고 "놓친 알람"으로 처리. */
        const val MISSED_AFTER_SEC = 120L
        const val LOOKAHEAD_DAYS = 8L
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
        store.save(data = changed)
        val cutoff = now.minusSeconds(MISSED_AFTER_SEC)
        val (missed, ring) = rings.partition { it.time.isBefore(cutoff) }
        return Collected(ring, missed)
    }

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
        } else {
            store.state.bases.remove(id)
        }
        if (!on) store.state.snoozes.removeAll { it.templateId == id }
        store.save()
    }

    fun snooze(ring: Ring, minutes: Int) {
        require(minutes in 1..30) { "미루기 시간은 1~30분이어야 합니다." }
        val now = clock()
        store.state.snoozes.add(Snooze(ring.templateId, ring.index, epoch(now.plusMinutes(minutes.toLong()))))
        store.addLog(ring.templateId, ring.index, "snooze", epoch(now))
        store.save(data = false)
    }

    fun complete(ring: Ring) {
        store.addLog(ring.templateId, ring.index, "done", epoch(clock()))
        store.save(data = false)
    }
}
