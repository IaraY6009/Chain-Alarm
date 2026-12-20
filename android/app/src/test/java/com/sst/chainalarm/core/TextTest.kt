package com.sst.chainalarm.core

import org.junit.Assert.*
import org.junit.Test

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

    @Test fun versionCompare() {
        assertEquals(listOf(1, 2, 3), parseVersion("v1.2.3"))
        assertTrue(isNewer("v1.10.0", "1.9.0"))
        assertFalse(isNewer("v1.0.0", "1.0.0"))
        assertFalse(isNewer("garbage", "1.0.0"))
    }
}
