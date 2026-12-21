package com.sst.chainalarm.core

import org.junit.Assert.*
import org.junit.Test
import java.time.LocalDateTime

class TextTest {
    @Test fun parseDurationCases() {
        assertEquals(5400, parseDuration("1h30m"))
        assertEquals(2700, parseDuration("45m"))
        assertEquals(90, parseDuration("90s"))
        assertEquals(5400, parseDuration("1:30:00"))
        assertEquals(150, parseDuration("2:30"))
        assertEquals(3903, parseDuration("1시간 5분 3초"))
        assertEquals(600, parseDuration("10"))
        assertEquals(7 * 86400, parseDuration("168h"))
        for (bad in listOf("0m", "", "abc", "-5m", "169h", "99999999h")) {
            try {
                parseDuration(bad); fail(bad)
            } catch (_: IllegalArgumentException) {
            }
        }
    }

    @Test fun formatDurationCases() {
        assertEquals("1시간 30분", formatDuration(5400))
        assertEquals("1분 30초", formatDuration(90))
    }

    @Test fun formatSnoozeCases() {
        assertEquals(listOf("5분", "1분 30초", "1분", "30분", "1분 15초"), listOf(300, 90, 60, 1800, 75).map { formatSnooze(it) })
    }

    @Test fun parseSnoozeCases() {
        assertEquals(90, parseSnooze("1", "30"))
        assertEquals(300, parseSnooze(" 5 ", ""))
        val bad = listOf("a" to "0" to "숫자", "1" to "60" to "0~59", "0" to "30" to "1분~30분", "30" to "1" to "1분~30분",
            "" to "" to "1분~30분", "-1" to "0" to "숫자")
        for ((ms, msg) in bad) {
            try {
                parseSnooze(ms.first, ms.second); fail("$ms")
            } catch (e: IllegalArgumentException) {
                assertTrue("$ms: ${e.message}", e.message!!.contains(msg))
            }
        }
    }

    @Test fun ampmCases() {
        assertEquals("오후" to "1:05", ampm(13, 5))
        assertEquals("오전" to "12:05", ampm(0, 5))
        assertEquals("오후" to "12:00", ampm(12, 0))
        assertEquals("오전" to "7:30", ampm(7, 30))
    }

    @Test fun formatWhenCases() {
        assertEquals("12월 22일 (화) 오전 7:30", formatWhen(LocalDateTime.of(2026, 12, 22, 7, 30)))
        assertEquals("12월 21일 (월) 오전 12:05", formatWhen(LocalDateTime.of(2026, 12, 21, 0, 5)))
        assertEquals("12월 22일 (화)", formatDate(LocalDateTime.of(2026, 12, 22, 7, 30)))
    }

    @Test fun remainingTextCases() {
        val n = LocalDateTime.of(2026, 12, 21, 4, 18)
        assertEquals("3시간 12분 후에 알람", remainingText(n, LocalDateTime.of(2026, 12, 21, 7, 30)))
        assertEquals("1분 이내에 알람", remainingText(n, n.plusSeconds(40)))
        assertEquals("12분 후에 알람", remainingText(n, n.plusMinutes(12)))
        assertEquals("3시간 후에 알람", remainingText(n, n.plusHours(3)))
        assertEquals("1일 2시간 후에 알람", remainingText(n, n.plusDays(1).plusHours(2).plusMinutes(5)))
        assertEquals("2일 후에 알람", remainingText(n, n.plusDays(2)))
        assertEquals("12분 후에 알람", remainingText(n, n.plusMinutes(11).plusSeconds(30)))
        assertEquals("켜진 알람이 없습니다", remainingText(n, null))
    }

    @Test fun timelineStateCases() {
        assertEquals(0.0 to 0, timelineState(0.0))
        assertEquals(1, timelineState(0.6 * 3.0).second)
        assertEquals(-1, timelineState(1.0).second)
        assertEquals(0.0, timelineState(4.0).first, 1e-9)
        assertEquals(1.0, timelineState(3.5).first, 1e-9)
    }

    @Test fun versionCompare() {
        assertEquals(listOf(1, 2, 3), parseVersion("v1.2.3"))
        assertTrue(isNewer("v1.10.0", "1.9.0"))
        assertFalse(isNewer("v1.0.0", "1.0.0"))
        assertFalse(isNewer("garbage", "1.0.0"))
    }
}
