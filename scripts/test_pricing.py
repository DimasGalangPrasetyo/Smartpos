import unittest

from pricing import (
    calculate_line_pricing,
    calculate_transaction_pricing,
)


class ProductDiscountTests(unittest.TestCase):
    def test_no_discount(self):
        result = calculate_line_pricing(10_000, 2)
        self.assertEqual(result.gross_subtotal, 20_000)
        self.assertEqual(result.discount_amount, 0)
        self.assertEqual(result.subtotal_after_discount, 20_000)

    def test_product_percentage_discount(self):
        result = calculate_line_pricing(10_000, 2, "PERCENT", 10)
        self.assertEqual(result.discount_amount, 2_000)
        self.assertEqual(result.subtotal_after_discount, 18_000)

    def test_product_fixed_discount_applies_per_unit(self):
        result = calculate_line_pricing(10_000, 3, "FIXED", 1_000)
        self.assertEqual(result.discount_amount, 3_000)
        self.assertEqual(result.subtotal_after_discount, 27_000)

    def test_percentage_uses_half_up_rounding(self):
        result = calculate_line_pricing(101, 1, "PERCENT", 50)
        self.assertEqual(result.discount_amount, 51)
        self.assertEqual(result.subtotal_after_discount, 50)

    def test_product_discount_of_100_percent(self):
        result = calculate_line_pricing(5_000, 2, "PERCENT", 100)
        self.assertEqual(result.discount_amount, 10_000)
        self.assertEqual(result.subtotal_after_discount, 0)

    def test_reject_percentage_above_100(self):
        with self.assertRaises(ValueError):
            calculate_line_pricing(10_000, 1, "PERCENT", 101)

    def test_reject_fixed_product_discount_above_unit_price(self):
        with self.assertRaises(ValueError):
            calculate_line_pricing(10_000, 2, "FIXED", 10_001)

    def test_reject_zero_or_negative_quantity(self):
        for quantity in (0, -1):
            with self.subTest(quantity=quantity), self.assertRaises(ValueError):
                calculate_line_pricing(10_000, quantity)

    def test_reject_negative_price(self):
        with self.assertRaises(ValueError):
            calculate_line_pricing(-1, 1)

    def test_reject_fractional_or_boolean_values(self):
        for value in (10.5, True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                calculate_line_pricing(value, 1)

    def test_none_discount_requires_zero_value(self):
        with self.assertRaises(ValueError):
            calculate_line_pricing(10_000, 1, "NONE", 1)

    def test_reject_unknown_discount_type(self):
        with self.assertRaises(ValueError):
            calculate_line_pricing(10_000, 1, "UNKNOWN", 0)


class TransactionDiscountTests(unittest.TestCase):
    def test_no_transaction_discount(self):
        result = calculate_transaction_pricing(25_000)
        self.assertEqual(result.discount_amount, 0)
        self.assertEqual(result.total_after_discount, 25_000)

    def test_transaction_percentage_discount(self):
        result = calculate_transaction_pricing(25_000, "PERCENT", 10)
        self.assertEqual(result.discount_amount, 2_500)
        self.assertEqual(result.total_after_discount, 22_500)

    def test_transaction_fixed_discount(self):
        result = calculate_transaction_pricing(25_000, "FIXED", 5_000)
        self.assertEqual(result.discount_amount, 5_000)
        self.assertEqual(result.total_after_discount, 20_000)

    def test_transaction_discount_of_100_percent(self):
        result = calculate_transaction_pricing(25_000, "PERCENT", 100)
        self.assertEqual(result.discount_amount, 25_000)
        self.assertEqual(result.total_after_discount, 0)

    def test_reject_fixed_discount_above_subtotal(self):
        with self.assertRaises(ValueError):
            calculate_transaction_pricing(25_000, "FIXED", 25_001)

    def test_reject_percentage_above_100(self):
        with self.assertRaises(ValueError):
            calculate_transaction_pricing(25_000, "PERCENT", 101)

    def test_reject_negative_transaction_subtotal(self):
        with self.assertRaises(ValueError):
            calculate_transaction_pricing(-1)

    def test_transaction_percentage_rounds_half_up(self):
        result = calculate_transaction_pricing(101, "PERCENT", 50)
        self.assertEqual(result.discount_amount, 51)
        self.assertEqual(result.total_after_discount, 50)


if __name__ == "__main__":
    unittest.main()
