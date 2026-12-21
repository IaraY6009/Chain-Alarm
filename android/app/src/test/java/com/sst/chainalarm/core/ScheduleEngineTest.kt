package com.sst.chainalarm.core

import org.junit.Assert.*
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.time.LocalDateTime

private fun d(y: Int, mo: Int, day: Int, h: Int = 0, mi: Int = 0, s: Int = 0) = LocalDateTime.of(y, mo, day, h, mi, s)

private fun tpl(type: String, anchor: Anchor?, steps: List<Step> = emptyList(), id: String = "T") =
    Template(id, "t", type, true, 300, anchor, steps)

class ScheduleTest {
    @Test fun weekdayFilter() {
        val a = Anchor(listOf(0, 2), 8, 0, true)
        assertEquals(listOf(d(2026, 12, 21, 8), d(2026, 12, 23, 8)), anchorOccurrences(a, d(2026, 12, 21), d(2026, 12, 27)))
    }

    @Test fun emptyDaysMeansDaily() {
        assertEquals(7, anchorOccurrences(Anchor(emptyList(), 8, 0, true), d(2026, 12, 21), d(2026, 12, 27, 23)).size)
    }

    @Test fun chainCrossesMidnight() {
        val t = tpl("static_chain", Anchor(emptyList(), 23, 50, true), listOf(Step("s", 1800)))
        assertEquals(listOf(Ring(d(2026, 12, 21, 0, 20), "T", 1)),
            ringsBetween(t, null, d(2026, 12, 20, 23, 55), d(2026, 12, 21, 1)))
    }

    @Test fun ringsFromAnchorBeforeWindow() {
        val t = tpl("static_chain", Anchor(emptyList(), 8, 0, true), listOf(Step("a", 3600), Step("b", 3600)))
        val r = ringsBetween(t, null, d(2026, 12, 21, 8, 30), d(2026, 12, 21, 10))
        assertEquals(listOf(d(2026, 12, 21, 9) to 1, d(2026, 12, 21, 10) to 2), r.map { it.time to it.index })
    }

    @Test fun disabledStepSkippedButCountsTime() {
        val t = tpl("static_chain", Anchor(emptyList(), 8, 0, true),
            listOf(Step("a", 600), Step("b", 600, enabled = false), Step("c", 600)))
        val r = ringsBetween(t, null, d(2026, 12, 21, 7), d(2026, 12, 21, 9))
        assertEquals(listOf(0 to 0, 10 to 1, 30 to 3), r.map { it.time.minute to it.index })
    }

    @Test fun dynamicUsesBase() {
        val t = tpl("dynamic_chain", null, listOf(Step("a", 60), Step("b", 60)))
        val base = d(2026, 12, 21, 10)
        assertEquals(listOf(d(2026, 12, 21, 10, 1), d(2026, 12, 21, 10, 2)),
            ringsBetween(t, base, base, d(2026, 12, 21, 11)).map { it.time })
        assertTrue(ringsBetween(t, null, base, d(2026, 12, 21, 11)).isEmpty())
        assertEquals(d(2026, 12, 21, 10, 2), chainEnd(t, base))
    }

    @Test fun disabledTemplateHasNoRings() {
        val t = tpl("static", Anchor(emptyList(), 8, 0, true)).copy(enabled = false)
        assertTrue(ringsBetween(t, null, d(2026, 12, 20), d(2026, 12, 23)).isEmpty())
    }

    @Test fun firstOccurrenceAfterIsStrict() {
        val a = Anchor(listOf(0), 8, 0, false)
        assertEquals(d(2026, 12, 28, 8), firstOccurrenceAfter(a, d(2026, 12, 21, 8)))
        assertEquals(d(2026, 12, 21, 8), firstOccurrenceAfter(a, d(2026, 12, 20, 9)))
    }
}

class EngineTest {
    @get:Rule val tmp = TemporaryFolder()
    private lateinit var store: Store
    private lateinit var eng: Engine
    private var now = d(2026, 12, 21, 10)
    private val start = d(2026, 12, 21, 10)

    @Before fun setUp() {
        store = Store(tmp.newFolder()).apply { load() }
        eng = Engine(store) { now }
    }

    private fun at(sec: Long): Collected {
        now = start.plusSeconds(sec)
        return eng.collect()
    }

    private fun addDynamic() = store.add(tpl("dynamic_chain", null, listOf(Step("a", 60), Step("b", 60)), id = "dyn").copy(enabled = false))
    private fun addDaily(h: Int = 10, m: Int = 1) = store.add(tpl("static", Anchor(emptyList(), h, m, true), id = "day"))

    @Test fun collectFiresOnce() {
        addDaily()
        eng.collect()
        assertEquals(1, at(60).ring.size)
        assertEquals(1, at(60).ring.size) // 같은 알람이 중복으로 쌓이지 않는다
        eng.complete(at(60).ring.single())
        assertEquals(0, at(60).ring.size)
    }

    @Test fun dynamicEnableAndAutoDisable() {
        addDynamic()
        eng.setEnabled("dyn", true)
        eng.collect()
        val first = at(61).ring
        assertEquals(listOf(0), first.map { it.index })
        eng.complete(first.single())
        assertEquals(listOf(1), at(121).ring.map { it.index })
        assertFalse(store.get("dyn")!!.enabled)
        assertFalse(store.state.bases.containsKey("dyn"))
    }

    @Test fun snoozeRefiresWithoutShiftingChain() {
        addDynamic()
        eng.setEnabled("dyn", true)
        eng.collect()
        val r = at(60).ring.single()
        eng.snooze(r, 300)
        val second = at(120).ring
        assertEquals(listOf(1), second.map { it.index })
        eng.complete(second.single())
        val again = at(360).ring
        assertEquals(listOf(0), again.map { it.index })
        eng.complete(again.single())
        assertTrue(at(420).ring.isEmpty())
    }

    @Test fun snoozeRange() {
        addDaily()
        eng.collect()
        val r = at(60).ring.single()
        for (bad in listOf(0, 59, 1801)) {
            try {
                eng.snooze(r, bad); fail()
            } catch (_: IllegalArgumentException) {
            }
        }
    }

    @Test fun engineSnoozeSeconds() {
        addDaily()
        eng.collect()
        val r = at(60).ring.single()
        eng.snooze(r, 90)
        assertEquals(epoch(now.plusSeconds(90)), store.state.snoozes.single().due, 0.001)
    }

    @Test fun collectSplitsMissed() {
        addDaily()
        store.state.lastSeen = epoch(d(2026, 12, 21, 9))
        now = d(2026, 12, 21, 12)
        val c = eng.collect()
        assertTrue(c.ring.isEmpty())
        assertEquals(listOf(d(2026, 12, 21, 10, 1)), c.missed.map { it.time })
    }

    @Test fun recentRingIsNotMissed() {
        addDaily()
        store.state.lastSeen = epoch(d(2026, 12, 21, 9))
        now = d(2026, 12, 21, 10, 2)
        assertEquals(1, eng.collect().ring.size)
    }

    @Test fun afterTickNextIsScheduled() {
        store.add(tpl("static_chain", Anchor(emptyList(), 10, 1, true), listOf(Step("b", 120)), id = "c"))
        eng.collect()
        assertEquals(d(2026, 12, 21, 10, 1), eng.nextRingTime())
        at(60)
        assertEquals(d(2026, 12, 21, 10, 3), eng.nextRingTime())
        at(180)
        assertEquals(d(2026, 12, 22, 10, 1), eng.nextRingTime())
    }

    @Test fun nextIncludesSnooze() {
        store.add(tpl("dynamic_chain", null, listOf(Step("a", 60), Step("b", 600)), id = "dyn").copy(enabled = false))
        eng.setEnabled("dyn", true)
        eng.collect()
        eng.snooze(at(60).ring.single(), 60)
        now = start.plusSeconds(61)
        assertEquals(start.plusSeconds(120), eng.nextRingTime()) // 미루기(120초)가 체인 다음 알람(660초)보다 먼저
    }

    @Test fun disableClearsSnoozes() {
        addDynamic()
        eng.setEnabled("dyn", true)
        eng.collect()
        eng.snooze(at(60).ring.single(), 300)
        eng.setEnabled("dyn", false)
        assertTrue(store.state.snoozes.isEmpty())
    }

    @Test fun collectAddsToPersistedPending() {
        addDynamic()
        eng.setEnabled("dyn", true)
        eng.collect()
        val c = at(61)
        assertEquals(listOf(0), c.ring.map { it.index })
        // 프로세스가 죽어도 대기 중 알람이 남아 있어야 한다
        val reloaded = Store(store.dir).apply { load() }
        assertEquals(listOf(0), reloaded.state.pending.map { it.index })
        // 응답하지 않은 알람은 다음 collect에도 계속 대기 목록에 있다
        assertEquals(listOf(0, 1), at(121).ring.map { it.index })
    }

    @Test fun completeRemovesOnlyThatRing() {
        addDynamic()
        eng.setEnabled("dyn", true)
        eng.collect()
        at(61)
        val both = at(121).ring
        eng.complete(both[1])
        assertEquals(listOf(0), store.state.pending.map { it.index })
        eng.complete(both[1]) // 이미 처리된 알람을 다시 완료해도 다른 알람은 그대로
        assertEquals(listOf(0), store.state.pending.map { it.index })
        assertEquals(1, store.state.log.count { it.action == "done" })
    }

    @Test fun snoozeRemovesFromPending() {
        addDaily()
        eng.collect()
        val r = at(60).ring.single()
        eng.snooze(r, 300)
        assertTrue(store.state.pending.isEmpty())
        assertEquals(listOf(0), at(360).ring.map { it.index })
    }

    @Test fun stalePendingBecomesMissed() {
        addDaily()
        eng.collect()
        at(60)
        now = start.plusHours(13)
        val c = eng.collect()
        assertTrue(c.ring.isEmpty())
        assertEquals(1, c.missed.size)
        assertTrue(store.state.pending.isEmpty())
    }

    @Test fun oneShotStaticArmsAndFinishes() {
        store.add(tpl("static", Anchor(emptyList(), 10, 1, false), id = "once").copy(enabled = false))
        eng.setEnabled("once", true)
        eng.collect()
        assertEquals(1, at(60).ring.size)
        assertFalse(store.get("once")!!.enabled)
    }

    @Test fun snoozeOfAnsweredRingIsIgnored() {
        addDaily()
        eng.collect()
        val r = at(60).ring.single()
        eng.complete(r)
        eng.snooze(r, 300)
        assertTrue(store.state.snoozes.isEmpty())
    }

    @Test fun disableClearsPending() {
        addDaily()
        eng.collect()
        at(60)
        eng.setEnabled("day", false)
        assertTrue(store.state.pending.isEmpty())
    }

    @Test fun enablingRepeatChainMidCycleSkipsRestOfCycle() {
        store.add(tpl("static_chain", Anchor(emptyList(), 10, 0, true), listOf(Step("b", 1800)), id = "c").copy(enabled = false))
        now = d(2026, 12, 21, 10, 10)
        eng.setEnabled("c", true)
        eng.collect()
        assertEquals(d(2026, 12, 22, 10, 0), eng.nextRingTime())
        now = d(2026, 12, 21, 10, 31)
        assertTrue(eng.collect().ring.isEmpty())
    }

    @Test fun pendingInDstOverlapCanBeCompleted() {
        val old = java.util.TimeZone.getDefault()
        java.util.TimeZone.setDefault(java.util.TimeZone.getTimeZone("America/New_York"))
        try {
            addDaily(1, 30)
            // 2026-11-01 01:30 EST (서머타임이 끝난 뒤 두 번째 01:30)
            store.state.pending.add(PendingRing("day", 0, java.time.Instant.parse("2026-11-01T06:30:00Z").epochSecond.toDouble()))
            val r = eng.pending().single()
            eng.complete(r)
            assertTrue(store.state.pending.isEmpty())
        } finally {
            java.util.TimeZone.setDefault(old)
        }
    }
}
