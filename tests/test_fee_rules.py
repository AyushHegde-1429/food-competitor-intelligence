import unittest

from fee_rules import SERVICE_FEE_RULES, estimate_service_fee, service_fee_basis


class ServiceFeeRuleTests(unittest.TestCase):
    def test_talabat_fee_clamps_at_minimum_and_maximum(self):
        cases = {
            17.99: 0.90,
            18.00: 0.90,
            52.00: 2.60,
            90.00: 4.50,
            120.00: 4.50,
        }
        for subtotal, expected in cases.items():
            with self.subTest(subtotal=subtotal):
                self.assertEqual(estimate_service_fee("Talabat", subtotal), expected)

    def test_noon_fee_clamps_at_minimum_and_maximum(self):
        cases = {
            37.99: 1.90,
            38.00: 1.90,
            52.00: 2.60,
            98.00: 4.90,
            120.00: 4.90,
        }
        for subtotal, expected in cases.items():
            with self.subTest(subtotal=subtotal):
                self.assertEqual(estimate_service_fee("Noon Food", subtotal), expected)

    def test_rules_are_explicitly_unverified_and_assume_prepaid(self):
        for rule in SERVICE_FEE_RULES.values():
            with self.subTest(platform=rule.platform):
                basis = service_fee_basis(rule.platform)
                self.assertEqual(basis["observed_on"], "2026-11-26")
                self.assertEqual(
                    basis["source"],
                    "Observed by the author in the app on 2026-11-26",
                )
                self.assertFalse(basis["verified"])
                self.assertEqual(basis["verification_status"], "unverified")
                self.assertTrue(basis["assumes_prepaid"])

    def test_missing_subtotal_is_not_estimated_and_invalid_amounts_fail(self):
        self.assertIsNone(estimate_service_fee("Talabat", None))
        with self.assertRaisesRegex(ValueError, "finite non-negative"):
            estimate_service_fee("Talabat", -1)
        with self.assertRaisesRegex(ValueError, "finite non-negative"):
            estimate_service_fee("Talabat", float("inf"))
        with self.assertRaisesRegex(ValueError, "No service-fee rule"):
            estimate_service_fee("Other Platform", 10)


if __name__ == "__main__":
    unittest.main()
