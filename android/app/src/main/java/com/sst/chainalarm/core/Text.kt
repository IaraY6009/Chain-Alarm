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

/** 미루기 시간 표시: '5분', '1분 30초'. */
fun formatSnooze(sec: Int): String = "${sec / 60}분" + if (sec % 60 != 0) " ${sec % 60}초" else ""

/** 분·초 입력 칸 -> 초. 빈 칸은 0. 문구는 PC 버전과 같다. */
fun parseSnooze(min: String, sec: String): Int {
    val (m, s) = listOf(min, sec).map {
        val t = it.trim()
        require(t.all { c -> c in '0'..'9' } && t.length <= 6) { "분과 초는 숫자로 입력해 주세요." }
        if (t.isEmpty()) 0 else t.toInt()
    }
    require(s <= 59) { "초는 0~59 사이여야 합니다." }
    val total = m * 60 + s
    require(total in SNOOZE_MIN_SEC..SNOOZE_MAX_SEC) { SNOOZE_ERROR }
    return total
}

/** (오전/오후, '7:30'). 0시는 오전 12시, 12시는 오후 12시. */
fun ampm(hour: Int, minute: Int): Pair<String, String> =
    (if (hour < 12) "오전" else "오후") to "${(hour % 12).let { if (it == 0) 12 else it }}:${"%02d".format(minute)}"

/** '12월 22일 (화)'. */
fun formatDate(t: java.time.LocalDateTime): String = "${t.monthValue}월 ${t.dayOfMonth}일 (${DAY_NAMES[t.dayOfWeek.value - 1]})"

/** '12월 22일 (화) 오전 7:30'. */
fun formatWhen(t: java.time.LocalDateTime): String = ampm(t.hour, t.minute).let { (a, hm) -> "${formatDate(t)} $a $hm" }

/** 머리말 문구: '3시간 12분 후에 알람'. 분은 올림, 1일 이상이면 분은 뺀다. */
fun remainingText(now: java.time.LocalDateTime, at: java.time.LocalDateTime?): String {
    if (at == null) return "켜진 알람이 없습니다"
    val ms = java.time.Duration.between(now, at).toMillis()
    if (ms < 60_000) return "1분 이내에 알람"
    val total = (ms + 59_999) / 60_000
    val d = total / 1440
    val h = total % 1440 / 60
    val m = total % 60
    val parts = if (d > 0) listOf("${d}일", if (h > 0) "${h}시간" else "")
    else listOf(if (h > 0) "${h}시간" else "", if (m > 0) "${m}분" else "")
    return parts.filter { it.isNotEmpty() }.joinToString(" ") + " 후에 알람"
}
fun formatDays(days: List<Int>): String = if (days.isEmpty()) "매일" else days.joinToString("") { DAY_NAMES[it] }

/** 튜토리얼 시간 막대 애니메이션(PC와 같은 수식): 4초 주기, 3초 동안 점 이동. */
const val TL_PERIOD = 4.0
const val TL_MOVE = 3.0
val TL_BELLS = listOf(0.0, 0.6, 0.9)
const val TL_BELL_WINDOW = 0.12

/** 애니메이션 시각 t(초) -> (점의 진행 비율 0~1, 흔들리는 종 번호 또는 -1). */
fun timelineState(t: Double): Pair<Double, Int> {
    val prog = minOf(1.0, (t % TL_PERIOD) / TL_MOVE)
    var bell = -1
    TL_BELLS.forEachIndexed { i, pos -> if (prog >= pos && prog < pos + TL_BELL_WINDOW) bell = i }
    return prog to bell
}
