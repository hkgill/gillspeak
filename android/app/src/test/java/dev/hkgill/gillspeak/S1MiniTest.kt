package dev.hkgill.gillspeak

import org.junit.Assert.assertEquals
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
    fun namedAsTheLicenceRequires() {
        assertEquals("S1-mini by Superwhisper", PolishModel.S1_MINI.title)
    }
}
