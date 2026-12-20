package com.sst.chainalarm.core

/** '1h30m', '45m', '90s', '1:30:00', '2:30'(분:초), '1시간 5분', '10'(분) -> 초. PC 버전과 동일. */
fun parseDuration(input: String): Int {
    val s = input.trim().lowercase().replace(" ", "")
    require(s.isNotEmpty()) { "시간을 입력하세요." }
    val total: Long = when {
        ":" in s -> {
            val parts = s.split(":")
            require(parts.size in 2..3 && parts.all { p -> p.isNotEmpty() && p.all { it.isDigit() } && p.length <= 9 }) { "시간 형식이 올바르지 않습니다." }
            val n = parts.map { it.toLong() }
            if (n.size == 3) n[0] * 3600 + n[1] * 60 + n[2] else n[0] * 60 + n[1]
        }
        s.all { it.isDigit() } -> {
            require(s.length <= 9) { "간격은 최대 7일(168시간)입니다." }
            s.toLong() * 60
        }
        else -> {
            val re = Regex("(\\d{1,9})(시간|h|m|분|s|초)")
            val tokens = re.findAll(s).toList()
            require(tokens.isNotEmpty() && tokens.joinToString("") { it.value } == s) {
                "시간 형식이 올바르지 않습니다. 예: 30m, 1h30m, 90s, 1:30:00"
            }
            tokens.sumOf {
                val n = it.groupValues[1].toLong()
                when (it.groupValues[2]) { "h", "시간" -> n * 3600; "m", "분" -> n * 60; else -> n }
            }
        }
    }
    require(total > 0) { "1초 이상이어야 합니다." }
    require(total <= MAX_OFFSET_SEC) { "간격은 최대 7일(168시간)입니다." }
    return total.toInt()
}

fun formatDuration(sec: Int): String {
    val h = sec / 3600
    val m = sec % 3600 / 60
    val s = sec % 60
    return listOfNotNull(if (h > 0) "${h}시간" else null, if (m > 0) "${m}분" else null, if (s > 0) "${s}초" else null)
        .joinToString(" ").ifEmpty { "0초" }
}

fun parseVersion(tag: String): List<Int>? {
    val parts = tag.trim().trimStart('v', 'V').split(".")
    val nums = parts.take(3).map { it.toIntOrNull() ?: return null }
    return nums + List(3 - nums.size) { 0 }
}

fun isNewer(tag: String, current: String): Boolean {
    val a = parseVersion(tag) ?: return false
    val b = parseVersion(current) ?: return false
    for (i in 0 until 3) if (a[i] != b[i]) return a[i] > b[i]
    return false
}

val DAY_NAMES = listOf("월", "화", "수", "목", "금", "토", "일")
fun formatDays(days: List<Int>): String = if (days.isEmpty()) "매일" else days.joinToString("") { DAY_NAMES[it] }
