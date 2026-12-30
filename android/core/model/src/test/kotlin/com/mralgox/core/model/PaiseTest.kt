package com.mralgox.core.model

import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test

class PaiseTest {
    @Test
    fun `groups digits the Indian way`() {
        assertEquals("₹0.00", Paise(0).format())
        assertEquals("₹999.05", Paise(99_905).format())
        assertEquals("₹1,000.00", Paise(100_000).format())
        assertEquals("₹12,34,567.00", Paise(123_456_700).format())
        assertEquals("₹1,23,45,678.90", Paise(1_234_567_890).format())
    }

    @Test
    fun `shows a sign so colour is never the only signal`() {
        assertEquals("+₹1.00", Paise(100).format(signed = true))
        assertEquals("-₹1.00", Paise(-100).format(signed = true))
        assertEquals("-₹0.05", Paise(-5).format())
        assertEquals("₹0.00", Paise(0).format(signed = true))
    }

    @Test
    fun `formats the smallest long`() {
        assertEquals("-₹92,23,37,20,36,85,47,758.08", Paise(Long.MIN_VALUE).format())
    }

    @Test
    fun `overflow fails instead of wrapping`() {
        assertThrows(ArithmeticException::class.java) { Paise(Long.MAX_VALUE) + Paise(1) }
        assertThrows(ArithmeticException::class.java) { Paise(Long.MAX_VALUE) * 2 }
    }
}
