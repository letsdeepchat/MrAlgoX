package com.mralgox.core.model

/** An exact amount of money in paise. Floating point never enters this type. */
@JvmInline
public value class Paise(
    public val value: Long,
) : Comparable<Paise> {
    public operator fun plus(other: Paise): Paise = Paise(Math.addExact(value, other.value))

    public operator fun minus(other: Paise): Paise = Paise(Math.subtractExact(value, other.value))

    public operator fun times(quantity: Int): Paise = Paise(Math.multiplyExact(value, quantity.toLong()))

    override fun compareTo(other: Paise): Int = value.compareTo(other.value)

    /** Rupees with Indian digit grouping, always signed when [signed] is true: `+₹12,34,567.00`. */
    public fun format(signed: Boolean = false): String {
        // BigInteger, because the absolute value of Long.MIN_VALUE does not fit in a Long.
        val absolute = value.toBigInteger().abs()
        val rupees = groupIndian((absolute / HUNDRED).toString())
        val paise = (absolute % HUNDRED).toString().padStart(2, '0')
        val sign =
            when {
                value < 0 -> "-"
                signed && value > 0 -> "+"
                else -> ""
            }
        return "$sign₹$rupees.$paise"
    }

    private companion object {
        val HUNDRED = 100.toBigInteger()

        fun groupIndian(digits: String): String {
            if (digits.length <= 3) return digits
            val head = digits.dropLast(3)
            val pairs =
                head
                    .reversed()
                    .chunked(2)
                    .joinToString(",")
                    .reversed()
            return "$pairs,${digits.takeLast(3)}"
        }
    }
}
