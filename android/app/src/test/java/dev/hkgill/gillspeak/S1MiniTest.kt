package dev.hkgill.gillspeak

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class S1MiniTest {
    @Test
    fun promptMatchesTheModelCardWordForWord() {
        // The literal string from the S1-mini model card, with the transcript filled in. The model was trained on
        // exactly this shape; a changed word or a missing think block gives blank or garbled output.
        val expected = "<|im_start|>system\n" +
            "You are a text normalizer for speech-to-text transcripts. The input begins with a control line " +
            "specifying the styling, structure, and context settings; clean the transcript to match those settings " +
            "and output only the cleaned text.<|im_end|>\n" +
            "<|im_start|>user\n" +
            "[Styling: semi-formal] [Structure: prose] [Context: general]\n" +
            "so um send the report by uh friday<|im_end|>\n" +
            "<|im_start|>assistant\n<think>\n\n</think>\n\n"
        assertEquals(expected, S1Mini.prompt("so um send the report by uh friday"))
    }

    @Test
    fun replyBudgetGrowsWithTheInput() {
        assertEquals(32, S1Mini.maxTokens(""))
        assertTrue(S1Mini.maxTokens("word ".repeat(200)) > S1Mini.maxTokens("word ".repeat(20)))
        // The longest pass, plus its reply, still fits the 4096-token context with room for the prompt.
        assertTrue(S1Mini.maxTokens("x".repeat(S1Mini.MAX_CHARS)) < 2048)
    }

    @Test
    fun polishModelIdsAreStable() {
        assertEquals(PolishModel.S1_MINI, PolishModel.fromId("s1-mini"))
        assertEquals(PolishModel.GEMMA, PolishModel.fromId("gemma"))
        assertNull(PolishModel.fromId(null))
        assertNull(PolishModel.fromId("something-else"))
    }

    @Test
    fun runsOnlyWhereEveryCoreHasDotProductAndFp16() {
        val modern = "processor\t: 0\nFeatures\t: fp asimd aes crc32 atomics fphp asimdhp asimddp i8mm\n\n" +
            "processor\t: 1\nFeatures\t: fp asimd fphp asimdhp asimddp\n"
        assertTrue(S1Mini.cpuSupports(modern))
        // A Cortex-A53: arm64 but no dot product or FP16 arithmetic, so llama.cpp's build would crash there.
        assertFalse(S1Mini.cpuSupports("processor\t: 0\nFeatures\t: fp asimd evtstrm aes pmull sha1 sha2 crc32\n"))
        // One older core among newer ones is enough to rule it out: the scheduler can move the work to any core.
        assertFalse(S1Mini.cpuSupports(modern + "processor\t: 2\nFeatures\t: fp asimd crc32\n"))
        assertFalse(S1Mini.cpuSupports(""))
    }

    @Test
    fun defaultPolishModelKeepsGemmaUsersAndOldPhonesOnGemma() {
        assertEquals(PolishModel.S1_MINI, defaultPolishModel(alreadyPolishing = false, s1MiniRuns = true))
        assertEquals(PolishModel.GEMMA, defaultPolishModel(alreadyPolishing = true, s1MiniRuns = true))
        assertEquals(PolishModel.GEMMA, defaultPolishModel(alreadyPolishing = false, s1MiniRuns = false))
    }

    @Test
    fun namedAsTheLicenceRequires() {
        assertEquals("S1-mini by Superwhisper", PolishModel.S1_MINI.title)
    }
}
