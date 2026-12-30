import json
import unittest
from pathlib import Path


FIXTURES = Path(__file__).with_name("referencia")
SOURCES = {
    "A": ("10.1038/419448a", "Resumen de Nature"),
    "B": ("10.1016/j.fbp.2020.06.007", "Resumen"),
    "C": ("10.1016/j.jfoodeng.2021.110484", "Resumen indexado"),
    "D": ("10.3390/pr11041272", "Texto"),
    "E": ("10.1093/ajcn/66.1.116", "Resumen indexado"),
    "F": ("10.3390/antiox8110551", "Texto"),
    "G": ("10.1016/j.foodchem.2015.11.028", "Métodos §2.2"),
}


class ReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs = json.loads((FIXTURES / "inputs-v1.json").read_text(encoding="utf-8"))
        cls.key = json.loads((FIXTURES / "key-v1.json").read_text(encoding="utf-8"))

    def test_public_sources_and_access(self):
        self.assertEqual(set(self.inputs), set(SOURCES) | {"H", "I"})
        for name, source in SOURCES.items():
            case = self.inputs[name]
            self.assertEqual((case["source"], case["location"]), source)
            self.assertTrue(case["observation"].strip())

    def test_lycopene_comparison_includes_measured_result_and_control(self):
        observation = self.inputs["E"]["observation"]
        self.assertIn("mayor con la pasta", observation)
        self.assertIn("ambos grupos", observation)
        self.assertIn("mismo perfil de isómeros", observation)

    def test_blind_inputs(self):
        self.assertTrue(self.inputs)
        for case in self.inputs.values():
            self.assertEqual(set(case), {"claim", "source", "location", "observation"})
            self.assertTrue(case["claim"].strip())
            for value in case.values():
                if value is not None:
                    self.assertIsInstance(value, str)
                    self.assertNotRegex(
                        value, r"(?i)extrapol|insuficiente|contradict|no demuestra|no respalda"
                    )

    def test_independent_synthetic_controls(self):
        opposite, missing = self.inputs["H"], self.inputs["I"]
        self.assertEqual(opposite["source"], "synthetic:01")
        self.assertIn("aumenta", opposite["claim"])
        self.assertIn("menor", opposite["observation"])
        self.assertEqual(missing["source"], "synthetic:02")
        self.assertIsNone(missing["location"])
        self.assertIsNone(missing["observation"])

    def test_approved_key_distinguishes_missing_and_opposite_evidence(self):
        self.assertEqual(self.key["approval"], "approved")
        expected = self.key["expected"]
        self.assertEqual(set(expected), set(self.inputs))
        self.assertEqual(
            {name: item["verdict"] for name, item in expected.items()},
            {
                "A": "direct",
                "B": "partial",
                "C": "extrapolation",
                "D": "extrapolation",
                "E": "partial",
                "F": "insufficient",
                "G": "insufficient",
                "H": "contradicted",
                "I": "inaccessible",
            },
        )
        for item in expected.values():
            self.assertTrue(item["reason"].strip())
