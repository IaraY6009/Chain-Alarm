package com.sst.chainalarm.core

import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID

/** 템플릿/알람 데이터 모델 (JSON schema 1, PC 버전과 동일 형식). */
val TYPES = listOf("static", "static_chain", "dynamic_chain")
val TYPE_NAMES = mapOf("static" to "일반 알람", "static_chain" to "정적 체인", "dynamic_chain" to "동적 체인")
const val MAX_OFFSET_SEC = 7 * 86400
const val SNOOZE_MIN_SEC = 60
const val SNOOZE_MAX_SEC = 1800
const val SNOOZE_ERROR = "미루기 시간은 1분~30분 사이여야 합니다."

fun newId(): String = UUID.randomUUID().toString().replace("-", "")

private fun req(cond: Boolean, msg: String) {
    if (!cond) throw IllegalArgumentException(msg)
}

private fun JSONObject.intIn(key: String, range: LongRange, msg: String, default: Int? = null): Int {
    if (!has(key) || isNull(key)) {
        req(default != null, msg)
        return default!!
    }
    val v = get(key)
    // PC 버전과 같이 정수만 허용(8.0 같은 실수는 거절)
    req((v is Int || v is Long) && (v as Number).toLong() in range, msg)
    return (v as Number).toInt()
}

private fun JSONObject.bool(key: String, default: Boolean): Boolean {
    if (!has(key) || isNull(key)) return default
    val v = get(key)
    req(v is Boolean, "'$key' 값은 true/false여야 합니다.")
    return v as Boolean
}

private fun JSONObject.strOrNull(key: String): String? {
    if (!has(key) || isNull(key)) return null
    val v = get(key)
    req(v is String, "'$key' 형식이 올바르지 않습니다.")
    return v as String
}

data class Alarm(val offsetSec: Int, val label: String, val sound: String?, val enabled: Boolean)

data class Anchor(
    val days: List<Int>, val hour: Int, val minute: Int, val repeat: Boolean,
    val label: String = "", val sound: String? = null,
) {
    fun toJson(): JSONObject = JSONObject()
        .put("days", JSONArray(days)).put("hour", hour).put("minute", minute)
        .put("repeat", repeat).put("label", label).put("sound", sound ?: JSONObject.NULL)

    companion object {
        fun fromJson(d: JSONObject): Anchor {
            val arr = if (d.has("days") && !d.isNull("days")) {
                val raw = d.get("days")
                req(raw is JSONArray, "요일(days)은 목록이어야 합니다.")
                raw as JSONArray
            } else JSONArray()
            val days = (0 until arr.length()).map {
                val v = arr.get(it)
                req((v is Int || v is Long) && (v as Number).toInt() in 0..6, "요일은 0(월)~6(일) 사이여야 합니다.")
                (v as Number).toInt()
            }.toSortedSet().toList()
            return Anchor(
                days = days,
                hour = d.intIn("hour", 0L..23L, "시(hour)는 0~23 사이여야 합니다."),
                minute = d.intIn("minute", 0L..59L, "분(minute)은 0~59 사이여야 합니다."),
                repeat = d.bool("repeat", true),
                label = d.strOrNull("label") ?: "",
                sound = d.strOrNull("sound"),
            )
        }
    }
}

data class Step(val label: String, val offsetSec: Int, val sound: String? = null, val enabled: Boolean = true) {
    fun toJson(): JSONObject = JSONObject().put("label", label).put("offset_sec", offsetSec)
        .put("sound", sound ?: JSONObject.NULL).put("enabled", enabled)

    companion object {
        fun fromJson(d: JSONObject) = Step(
            label = d.strOrNull("label") ?: "",
            offsetSec = d.intIn("offset_sec", 1L..MAX_OFFSET_SEC.toLong(), "체인 간격은 1초 이상 7일 이하여야 합니다."),
            sound = d.strOrNull("sound"),
            enabled = d.bool("enabled", true),
        )
    }
}

data class Template(
    val id: String, val name: String, val type: String, val enabled: Boolean, val snoozeSec: Int,
    val anchor: Anchor?, val steps: List<Step> = emptyList(),
) {
    fun toJson(): JSONObject = JSONObject().put("id", id).put("name", name).put("type", type)
        .put("enabled", enabled).put("snooze_sec", snoozeSec)
        .put("snooze_min", (snoozeSec / 60).coerceIn(1, 30)) // 이전 버전 호환용
        .put("anchor", anchor?.toJson() ?: JSONObject.NULL)
        .put("steps", JSONArray(steps.map { it.toJson() }))

    /** (기준 시각부터 누적 초, 라벨, 알람음, 활성). 인덱스 = 알람 인덱스. */
    fun alarms(): List<Alarm> {
        val out = mutableListOf<Alarm>()
        if (anchor != null) out.add(Alarm(0, anchor.label.ifEmpty { name }, anchor.sound, true))
        var total = 0
        for (s in steps) {
            total += s.offsetSec
            out.add(Alarm(total, s.label.ifEmpty { "${out.size + 1}번째 알람" }, s.sound, s.enabled))
        }
        return out
    }

    /** 유효성 검사(편집 후 저장 전에 사용). */
    fun validated(): Template = fromJson(toJson())

    companion object {
        fun fromJson(d: JSONObject): Template {
            val type = d.optString("type")
            req(type in TYPES, "알 수 없는 템플릿 종류입니다: $type")
            // snooze_sec(v1.2~)이 있으면 그것, 없으면 이전 버전의 snooze_min
            val snooze = if (d.has("snooze_sec") && !d.isNull("snooze_sec")) {
                d.intIn("snooze_sec", SNOOZE_MIN_SEC.toLong()..SNOOZE_MAX_SEC.toLong(), SNOOZE_ERROR)
            } else d.intIn("snooze_min", 1L..30L, SNOOZE_ERROR, default = 5) * 60
            var anchor = if (d.has("anchor") && !d.isNull("anchor")) {
                val a = d.get("anchor")
                req(a is JSONObject, "anchor 형식이 올바르지 않습니다.")
                Anchor.fromJson(a as JSONObject)
            } else null
            val stepsArr = if (d.has("steps") && !d.isNull("steps")) {
                val s = d.get("steps")
                req(s is JSONArray, "steps 형식이 올바르지 않습니다.")
                s as JSONArray
            } else JSONArray()
            var steps = (0 until stepsArr.length()).map {
                val s = stepsArr.get(it)
                req(s is JSONObject, "step 형식이 올바르지 않습니다.")
                Step.fromJson(s as JSONObject)
            }
            if (type == "dynamic_chain") {
                req(steps.isNotEmpty(), "동적 체인에는 알람이 1개 이상 필요합니다.")
                anchor = null
            } else {
                req(anchor != null, "기준 시각(anchor)이 필요합니다.")
            }
            if (type == "static") steps = emptyList()
            val id = d.strOrNull("id")?.ifEmpty { null } ?: newId()
            return Template(
                id = id, name = (d.strOrNull("name") ?: "").ifEmpty { "이름 없음" }, type = type,
                enabled = d.bool("enabled", false), snoozeSec = snooze, anchor = anchor, steps = steps,
            )
        }
    }
}

/** 울리는 시각에 영향을 주는 변경인지(이름/라벨/알람음 변경은 해당 없음). */
fun scheduleChanged(old: Template, new: Template): Boolean {
    if (old.type != new.type) return true
    val a = old.anchor
    val b = new.anchor
    if ((a == null) != (b == null)) return true
    return a != null && b != null &&
        (a.days != b.days || a.hour != b.hour || a.minute != b.minute || a.repeat != b.repeat)
}
