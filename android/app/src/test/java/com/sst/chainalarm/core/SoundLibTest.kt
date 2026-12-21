package com.sst.chainalarm.core

import org.junit.Assert.*
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File

class SoundLibTest {
    @get:Rule val tmp = TemporaryFolder()
    private lateinit var dir: File
    private lateinit var store: Store
    private val sounds get() = store.soundsDir

    @Before fun setUp() {
        dir = tmp.newFolder()
        store = Store(dir).apply { load() }
        for (n in listOf("a.wav", "b.mp3", "c.wav")) File(sounds, n).writeText("x")
        store.add(Template("t1", "t", "static_chain", true, 300, Anchor(emptyList(), 7, 0, true, "", "a.wav"),
            listOf(Step("s", 60, "a.wav"), Step("u", 60, "b.mp3"))))
        store.save()
    }

    private fun reloaded() = Store(dir).apply { load() }

    private fun assertFails(msg: String, f: () -> Unit) {
        try {
            f(); fail("expected: $msg")
        } catch (e: IllegalArgumentException) {
            assertTrue("${e.message} !~ $msg", e.message!!.contains(msg))
        }
    }

    @Test fun orderedUsesOrderFileThenName() {
        File(dir, "sound_order.json").writeText("""["c.wav", "gone.wav"]""")
        assertEquals(listOf("c.wav", "a.wav", "b.mp3"), SoundLib.ordered(store))
    }

    @Test fun orderedHidesDefault() {
        File(sounds, "default.wav").writeText("x")
        assertFalse("default.wav" in SoundLib.ordered(store))
    }

    @Test fun corruptOrderFileFallsBackToNames() {
        File(dir, "sound_order.json").writeText("{bad")
        assertEquals(listOf("a.wav", "b.mp3", "c.wav"), SoundLib.ordered(store))
    }

    @Test fun movePersists() {
        SoundLib.move(store, "c.wav", -1)
        assertEquals(listOf("a.wav", "c.wav", "b.mp3"), SoundLib.ordered(store))
        SoundLib.move(store, "a.wav", -1)
        assertEquals(listOf("a.wav", "c.wav", "b.mp3"), SoundLib.ordered(store))
        SoundLib.move(store, "b.mp3", 1)
        assertEquals(listOf("a.wav", "c.wav", "b.mp3"), SoundLib.ordered(store))
    }

    @Test fun renameUpdatesTemplatesAndOrder() {
        SoundLib.move(store, "c.wav", -2)
        assertEquals("새소리.wav", SoundLib.rename(store, "a.wav", "새소리"))
        val t = reloaded().templates[0]
        assertEquals(listOf("새소리.wav", "새소리.wav", "b.mp3"), listOf(t.anchor!!.sound, t.steps[0].sound, t.steps[1].sound))
        assertEquals(listOf("c.wav", "새소리.wav", "b.mp3"), SoundLib.ordered(reloaded()))
        assertFalse(File(sounds, "a.wav").exists())
    }

    @Test fun renameRejects() {
        for ((stem, msg) in listOf("" to "이름을 입력", "  " to "이름을 입력", "a/b" to "쓸 수 없는", "x?" to "쓸 수 없는",
            "c" to "이미 있는", "default" to "쓸 수 없는")) {
            assertFails(msg) { SoundLib.rename(store, "a.wav", stem) }
        }
        assertTrue(File(sounds, "a.wav").exists())
    }

    @Test fun renameSameNameIsNoop() {
        assertEquals("a.wav", SoundLib.rename(store, "a.wav", "a"))
    }

    @Test fun deleteResetsRefsAndCounts() {
        assertEquals(2, SoundLib.uses(store, "a.wav"))
        assertEquals(2, SoundLib.delete(store, "a.wav"))
        val t = reloaded()
        assertNull(t.templates[0].anchor!!.sound)
        assertNull(t.templates[0].steps[0].sound)
        assertFalse("a.wav" in SoundLib.ordered(t))
        assertFalse(File(sounds, "a.wav").exists())
    }

    @Test fun defaultProtected() {
        File(sounds, "default.wav").writeText("x")
        assertFails("기본 알람음") { SoundLib.rename(store, "default.wav", "x") }
        assertFails("기본 알람음") { SoundLib.delete(store, "default.wav") }
        assertFails("기본 알람음") { SoundLib.move(store, "default.wav", 1) }
    }

    @Test fun missingSound() {
        assertFails("찾을 수 없") { SoundLib.rename(store, "zzz.wav", "x") }
    }

    @Test fun stageCopiesOutsideTheListThenAddMovesIt() {
        // 복사(느림)는 잠금 밖 stage에서, 잠금 안 add는 이름 바꾸기와 순서 쓰기만
        val staged = SoundLib.stage(sounds, "zz".byteInputStream())
        assertTrue(staged.exists())
        assertEquals(listOf("a.wav", "b.mp3", "c.wav"), SoundLib.ordered(store))
        val name = SoundLib.add(store, "new.wav", staged)
        assertEquals("new.wav", name)
        assertFalse(staged.exists())
        assertEquals("zz", File(sounds, "new.wav").readText())
        assertEquals("new.wav", SoundLib.ordered(store).last())
    }

    @Test fun stageFailureLeavesNothing() {
        val bad = object : java.io.InputStream() {
            override fun read(): Int = throw java.io.IOException("read failed")
        }
        try {
            SoundLib.stage(sounds, bad); fail("expected IOException")
        } catch (_: java.io.IOException) {
        }
        assertEquals(setOf("a.wav", "b.mp3", "c.wav"), sounds.list()!!.toSet())
    }

    @Test fun oldStagingLeftoversArePurged() {
        val old = File(sounds, ".incoming-1.tmp").apply { writeText("x"); setLastModified(System.currentTimeMillis() - 3_600_000) }
        val fresh = File(sounds, ".incoming-2.tmp").apply { writeText("x") }
        SoundLib.stage(sounds, "y".byteInputStream()).delete()
        assertFalse(old.exists())
        assertTrue(fresh.exists())  // 다른 추가가 복사 중일 수 있는 최근 것은 그대로
        assertEquals(listOf("a.wav", "b.mp3", "c.wav"), SoundLib.ordered(store))
    }

    @Test fun addGoesLast() {
        SoundLib.move(store, "c.wav", -2)
        val name = SoundLib.add(store, "0new.wav", "y".byteInputStream())
        assertEquals(name, SoundLib.ordered(store).last())
        assertEquals("c.wav", SoundLib.ordered(store).first())
    }
}
