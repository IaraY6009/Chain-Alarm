package com.sst.chainalarm.core

import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File

class ModelStoreTest {
    @get:Rule val tmp = TemporaryFolder()

    private fun sample(type: String = "static_chain") = Template(
        id = newId(), name = "t", type = type, enabled = true, snoozeSec = 300,
        anchor = if (type == "dynamic_chain") null else Anchor(listOf(0, 2), 8, 0, true, "a", null),
        steps = if (type == "static") emptyList() else listOf(Step("s1", 600, "x.wav", true), Step("s2", 300, null, false)),
    )

    @Test fun roundTrip() {
        for (type in TYPES) {
            val t = sample(type)
            assertEquals(t, Template.fromJson(JSONObject(t.toJson().toString())))
        }
    }

    @Test fun rejectsInvalid() {
        val mutations: List<(JSONObject) -> Unit> = listOf(
            { it.put("type", "weird") },
            { it.put("snooze_sec", 59) },
            { it.put("snooze_sec", 1801) },
            { it.remove("snooze_sec"); it.put("snooze_min", 0) },
            { it.remove("snooze_sec"); it.put("snooze_min", 31) },
            { it.put("snooze_sec", 90.0) },
            { it.getJSONObject("anchor").put("hour", 24) },
            { it.getJSONObject("anchor").put("days", org.json.JSONArray(listOf(7))) },
            { it.getJSONArray("steps").getJSONObject(0).put("offset_sec", 0) },
            { it.getJSONArray("steps").getJSONObject(0).put("offset_sec", 7 * 86400 + 1) },
            { it.getJSONObject("anchor").put("repeat", "false") },
            { it.put("enabled", "true") },
            { it.put("anchor", JSONObject.NULL) },
            { it.put("type", "dynamic_chain"); it.put("steps", org.json.JSONArray()) },
            { it.getJSONObject("anchor").put("hour", 8.0) },
            { it.getJSONObject("anchor").put("days", "0,1") },
            { it.put("name", 123) },
        )
        mutations.forEachIndexed { i, m ->
            val d = JSONObject(sample().toJson().toString())
            m(d)
            try {
                Template.fromJson(d)
                fail("mutation $i should be rejected")
            } catch (_: IllegalArgumentException) {
            }
        }
    }

    @Test fun alarmsCumulative() {
        val t = sample().copy(steps = listOf(Step("a", 600, null, true), Step("b", 300, null, true)))
        assertEquals(listOf(0, 600, 900), t.alarms().map { it.offsetSec })
        val d = sample("dynamic_chain").copy(steps = listOf(Step("a", 60, null, true), Step("b", 120, null, true)))
        assertEquals(listOf(60, 180), d.alarms().map { it.offsetSec })
    }

    @Test fun readsPcExport() {
        val s = Store(tmp.newFolder()).apply { load() }
        assertEquals(2, s.importJson(PC_EXPORT))
        val a = s.templates[0]
        assertEquals("아침 약", a.name)
        assertEquals(listOf(0, 1, 2, 3, 4), a.anchor!!.days)
        assertEquals(1800, a.steps[0].offsetSec)
        assertEquals("beep.wav", a.steps[0].sound)
        assertFalse(a.enabled) // 가져온 템플릿은 꺼진 상태
        assertEquals("dynamic_chain", s.templates[1].type)
    }

    @Test fun exportIsPcCompatible() {
        val s = Store(tmp.newFolder()).apply { load() }
        s.importJson(PC_EXPORT)
        val doc = JSONObject(s.exportJson())
        assertEquals(1, doc.getInt("schema"))
        val t = doc.getJSONArray("templates").getJSONObject(0)
        assertEquals(1800, t.getJSONArray("steps").getJSONObject(0).getInt("offset_sec"))
        assertEquals(5, t.getInt("snooze_min"))
        assertEquals(300, t.getInt("snooze_sec"))
    }

    @Test fun snoozeWritesBoth() {
        val d = sample().copy(snoozeSec = 90).toJson()
        assertEquals(90, d.getInt("snooze_sec"))
        assertEquals(1, d.getInt("snooze_min"))
        assertEquals(30, sample().copy(snoozeSec = 1800).toJson().getInt("snooze_min"))
    }

    @Test fun snoozeSecWinsOverOldMinutes() {
        val d = JSONObject(sample().toJson().toString()).put("snooze_sec", 90).put("snooze_min", 10)
        assertEquals(90, Template.fromJson(d).snoozeSec)
        d.remove("snooze_sec")
        assertEquals(600, Template.fromJson(d).snoozeSec) // 이전 버전 파일: 분만 있음
    }

    @Test fun moveById() {
        val s = Store(tmp.newFolder()).apply { load() }
        for (id in listOf("t1", "t2", "t3")) s.add(sample().copy(id = id))
        s.move("t3", 0)
        assertEquals(listOf("t3", "t1", "t2"), s.templates.map { it.id })
        s.move("없음", 0)
        assertEquals(listOf("t3", "t1", "t2"), s.templates.map { it.id })
        s.move("t1", 99)
        assertEquals(listOf("t3", "t2", "t1"), s.templates.map { it.id })
        s.move("t1", -5)
        assertEquals(listOf("t1", "t3", "t2"), s.templates.map { it.id })
    }

    @Test fun exportSelected() {
        val s = Store(tmp.newFolder()).apply { load() }
        for (id in listOf("t1", "t2", "t3")) s.add(sample().copy(id = id))
        fun ids(text: String) = JSONObject(text).getJSONArray("templates").let { a -> (0 until a.length()).map { a.getJSONObject(it).getString("id") } }
        assertEquals(listOf("t2"), ids(s.exportJson(listOf("t2"))))
        assertEquals(listOf("t1", "t3"), ids(s.exportJson(setOf("t3", "t1")))) // 목록 순서 유지
        assertEquals(listOf("t1", "t2", "t3"), ids(s.exportJson()))
    }

    @Test fun importTwiceGetsNewIds() {
        val s = Store(tmp.newFolder()).apply { load() }
        s.importJson(PC_EXPORT)
        s.importJson(PC_EXPORT)
        assertEquals(4, s.templates.map { it.id }.toSet().size)
    }

    @Test fun importInvalidAddsNothing() {
        val s = Store(tmp.newFolder()).apply { load() }
        val bad = JSONObject(PC_EXPORT)
        bad.getJSONArray("templates").put(JSONObject().put("type", "weird"))
        try {
            s.importJson(bad.toString()); fail()
        } catch (_: IllegalArgumentException) {
        }
        try {
            s.importJson("not json"); fail()
        } catch (_: IllegalArgumentException) {
        }
        assertTrue(s.templates.isEmpty())
    }

    @Test fun saveLoadRoundTrip() {
        val dir = tmp.newFolder()
        val s = Store(dir).apply { load() }
        val t = sample()
        s.add(t)
        s.state.bases[t.id] = 123.0
        s.state.snoozes.add(Snooze(t.id, 1, 456.0))
        s.save()
        val s2 = Store(dir).apply { load() }
        assertEquals(listOf(t), s2.templates)
        assertEquals(123.0, s2.state.bases[t.id]!!, 0.0)
        assertEquals(Snooze(t.id, 1, 456.0), s2.state.snoozes[0])
    }

    @Test fun corruptStateResets() {
        val dir = tmp.newFolder()
        File(dir, "state.json").writeText("""{"bases":{"x":"abc"},"snoozes":[1]}""")
        File(dir, "data.json").writeText("{")
        val s = Store(dir).apply { load() }
        assertTrue(s.templates.isEmpty())
        assertTrue(s.state.bases.isEmpty())
        assertEquals(2, s.recovered.size)
        assertEquals(2, dir.listFiles()!!.count { it.name.endsWith(".bak") })
    }

    @Test fun removeClearsState() {
        val s = Store(tmp.newFolder()).apply { load() }
        val t = sample()
        s.add(t)
        s.state.bases[t.id] = 1.0
        s.state.snoozes.add(Snooze(t.id, 0, 1.0))
        s.remove(t.id)
        assertNull(s.get(t.id))
        assertTrue(s.state.bases.isEmpty())
        assertTrue(s.state.snoozes.isEmpty())
    }

    @Test fun saveStateOnlyKeepsData() {
        val dir = tmp.newFolder()
        val s = Store(dir).apply { load() }
        s.add(sample())
        s.save()
        File(dir, "data.json").delete()
        s.save(data = false)
        assertFalse(File(dir, "data.json").exists())
        assertTrue(File(dir, "state.json").exists())
    }

    companion object {
        val PC_EXPORT = """{
  "schema": 1,
  "templates": [
    {
      "id": "a1",
      "name": "아침 약",
      "type": "static_chain",
      "enabled": true,
      "snooze_min": 5,
      "anchor": {
        "days": [
          0,
          1,
          2,
          3,
          4
        ],
        "hour": 8,
        "minute": 0,
        "repeat": true,
        "label": "기상",
        "sound": null
      },
      "steps": [
        {
          "label": "식후 약",
          "offset_sec": 1800,
          "sound": "beep.wav",
          "enabled": true
        }
      ]
    },
    {
      "id": "d1",
      "name": "세탁",
      "type": "dynamic_chain",
      "enabled": false,
      "snooze_min": 10,
      "anchor": null,
      "steps": [
        {
          "label": "세탁 끝",
          "offset_sec": 3600,
          "sound": null,
          "enabled": true
        }
      ]
    }
  ]
}"""
    }

    @Test fun nullOptionalFieldsUseDefaults() {
        val d = JSONObject(sample().toJson().toString())
        d.put("name", JSONObject.NULL).put("enabled", JSONObject.NULL).put("snooze_min", JSONObject.NULL)
            .put("snooze_sec", JSONObject.NULL)
        d.getJSONObject("anchor").put("days", JSONObject.NULL).put("repeat", JSONObject.NULL).put("label", JSONObject.NULL)
        d.getJSONArray("steps").getJSONObject(0).put("label", JSONObject.NULL).put("enabled", JSONObject.NULL)
        val t = Template.fromJson(d)
        assertEquals(emptyList<Int>(), t.anchor!!.days)
        assertTrue(t.anchor!!.repeat)
        assertEquals(300, t.snoozeSec)
        assertFalse(t.enabled)
        assertTrue(t.steps[0].enabled)
    }

    @Test fun importAcceptsUtf8Bom() {
        val s = Store(tmp.newFolder()).apply { load() }
        val text = "\uFEFF" + JSONObject().put("schema", 1).put("templates", org.json.JSONArray(listOf(sample().toJson()))).toString()
        assertEquals(1, s.importJson(text))
    }

    @Test fun importRejectsNewerSchema() {
        val s = Store(tmp.newFolder()).apply { load() }
        val text = JSONObject().put("schema", 2).put("templates", org.json.JSONArray(listOf(sample().toJson()))).toString()
        try {
            s.importJson(text); fail()
        } catch (e: IllegalArgumentException) {
            assertTrue(e.message!!.contains("새로운 버전"))
        }
    }

    @Test fun deeplyNestedJsonIsIllegalArgument() {
        try {
            parseTemplates("{\"templates\":" + "[".repeat(200_000))
            fail()
        } catch (_: IllegalArgumentException) {
        }
    }

    @Test fun scheduleChangedIgnoresLabelAndSound() {
        val t = sample()
        val a = t.anchor!!
        assertFalse(scheduleChanged(t, t.copy(anchor = a.copy(label = "x", sound = "y.wav"), name = "n")))
        assertTrue(scheduleChanged(t, t.copy(anchor = a.copy(hour = 9))))
        assertTrue(scheduleChanged(t, t.copy(anchor = a.copy(days = listOf(1)))))
        assertTrue(scheduleChanged(t, t.copy(anchor = a.copy(repeat = false))))
        assertTrue(scheduleChanged(t, t.copy(type = "static")))
    }
}
