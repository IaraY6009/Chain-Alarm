package com.sst.chainalarm.core

import java.time.LocalDateTime
import java.time.ZoneId

/** 시간 계산(순수 함수). 모든 시각은 로컬 시각. */
data class Ring(val time: LocalDateTime, val templateId: String, val index: Int)

fun epoch(t: LocalDateTime): Double = t.atZone(ZoneId.systemDefault()).toInstant().toEpochMilli() / 1000.0

fun fromEpoch(sec: Double): LocalDateTime =
    LocalDateTime.ofInstant(java.time.Instant.ofEpochMilli(Math.round(sec * 1000)), ZoneId.systemDefault())

/** [start, end] 구간의 기준 시각 발생 목록. */
fun anchorOccurrences(a: Anchor, start: LocalDateTime, end: LocalDateTime): List<LocalDateTime> {
    val out = mutableListOf<LocalDateTime>()
    var day = start.toLocalDate()
    while (!day.isAfter(end.toLocalDate())) {
        if (a.days.isEmpty() || (day.dayOfWeek.value - 1) in a.days) {
            val t = day.atTime(a.hour, a.minute)
            if (!t.isBefore(start) && !t.isAfter(end)) out.add(t)
        }
        day = day.plusDays(1)
    }
    return out
}

/** t보다 엄격히 뒤의 첫 발생. */
fun firstOccurrenceAfter(a: Anchor, t: LocalDateTime): LocalDateTime =
    anchorOccurrences(a, t.plusSeconds(1), t.plusDays(8)).first()

fun chainLength(t: Template): Int = t.alarms().lastOrNull()?.offsetSec ?: 0

fun chainEnd(t: Template, base: LocalDateTime): LocalDateTime = base.plusSeconds(chainLength(t).toLong())

/** 동적 체인/1회 알람은 state의 base로 시작 시각을 정한다. */
fun usesBase(t: Template): Boolean = t.type == "dynamic_chain" || (t.anchor != null && !t.anchor.repeat)

/** start < time <= end 인 활성 알람 목록(시간순). */
fun ringsBetween(t: Template, base: LocalDateTime?, start: LocalDateTime, end: LocalDateTime): List<Ring> {
    if (!t.enabled) return emptyList()
    val bases = if (usesBase(t)) listOfNotNull(base)
    else anchorOccurrences(t.anchor!!, start.minusSeconds(chainLength(t).toLong()), end)
        // 반복 알람의 base는 "켠 시각": 그 전에 시작된 회차는 울리지 않는다
        .filter { base == null || !it.isBefore(base) }
    val alarms = t.alarms()
    val rings = mutableListOf<Ring>()
    for (b in bases) {
        alarms.forEachIndexed { idx, a ->
            val time = b.plusSeconds(a.offsetSec.toLong())
            if (a.enabled && time.isAfter(start) && !time.isAfter(end)) rings.add(Ring(time, t.id, idx))
        }
    }
    return rings.sortedWith(compareBy({ it.time }, { it.index }))
}
