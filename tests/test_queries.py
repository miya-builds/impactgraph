"""Query tests: build a real Relate store from the example and interrogate it."""

import os
import tempfile
import unittest

from impactgraph import extract, graph, queries

SHOP = os.path.join(os.path.dirname(__file__), "..", "examples", "shop")


class QueriesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.store = os.path.join(cls.tmp.name, "shop.rl")
        graph.build_store(extract.extract(SHOP), cls.store)
        cls.db = graph.open_store(cls.store)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_store_persists_on_disk(self):
        self.assertTrue(os.path.exists(self.store))
        self.assertGreater(os.path.getsize(self.store), 0)
        stats = graph.store_stats(self.db)
        self.assertEqual(stats["Class"], 4)
        self.assertEqual(stats["INHERITS"], 1)

    def test_impact_of_tax(self):
        result = queries.impact_of(self.db, "shop.pricing.calculate_tax")
        self.assertTrue(result["found"])
        by_qname = {r["qname"]: r["depth"] for r in result["affected"]}
        self.assertEqual(by_qname["shop.pricing.apply_discount"], 1)
        self.assertEqual(by_qname["shop.payments.charge"], 1)
        self.assertEqual(by_qname["shop.orders.create_order"], 2)
        self.assertIn("main.run", by_qname)

    def test_impact_by_simple_name(self):
        result = queries.impact_of(self.db, "calculate_tax")
        self.assertTrue(result["found"])
        self.assertEqual(result["symbol"], "shop.pricing.calculate_tax")

    def test_impact_unknown_symbol(self):
        result = queries.impact_of(self.db, "no.such.symbol")
        self.assertFalse(result["found"])

    def test_path_between(self):
        result = queries.path_between(self.db, "main.run", "shop.pricing.calculate_tax")
        self.assertTrue(result["found"])
        self.assertEqual(result["nodes"][0], "main.run")
        self.assertEqual(result["nodes"][-1], "shop.pricing.calculate_tax")
        self.assertEqual(len(result["edges"]), len(result["nodes"]) - 1)

    def test_path_missing(self):
        result = queries.path_between(self.db, "shop.notify.send_receipt",
                                      "shop.inventory.check_stock")
        self.assertFalse(result["found"])

    def test_search(self):
        result = queries.search_symbols(self.db, "discount")
        qnames = {r["qname"] for r in result["results"]}
        self.assertIn("shop.pricing.apply_discount", qnames)
        hit = next(r for r in result["results"]
                   if r["qname"] == "shop.pricing.apply_discount")
        self.assertGreaterEqual(hit["depends_on"], 1)
        self.assertGreaterEqual(hit["depended_on_by"], 1)


if __name__ == "__main__":
    unittest.main()
