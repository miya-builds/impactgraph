"""Extractor tests against the bundled example codebase."""

import os
import unittest

from impactgraph import extract

SHOP = os.path.join(os.path.dirname(__file__), "..", "examples", "shop")


class ExtractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = extract.extract(SHOP)

    def edge_set(self, kind):
        return {(e.src, e.dst) for e in self.graph.edges if e.kind == kind}

    def test_node_kinds_present(self):
        labels = {n.label for n in self.graph.nodes.values()}
        self.assertEqual(labels, {"File", "Module", "Class", "Function"})

    def test_known_symbols(self):
        for qname in (
            "shop.pricing.calculate_tax",
            "shop.pricing.apply_discount",
            "shop.orders.create_order",
            "shop.checkout.checkout",
            "shop.models.ExpressOrder",
            "main.run",
        ):
            self.assertIn(qname, self.graph.nodes)

    def test_calls_edges(self):
        calls = self.edge_set("CALLS")
        self.assertIn(("shop.checkout.checkout", "shop.orders.create_order"), calls)
        self.assertIn(("shop.checkout.checkout", "shop.payments.charge"), calls)
        self.assertIn(("shop.pricing.apply_discount", "shop.pricing.calculate_tax"), calls)
        self.assertIn(("shop.payments.charge", "shop.pricing.calculate_tax"), calls)
        self.assertIn(("shop.orders.create_order", "shop.pricing.apply_discount"), calls)
        self.assertIn(("main.run", "shop.checkout.checkout"), calls)

    def test_imports_edges(self):
        imports = self.edge_set("IMPORTS")
        self.assertIn(("shop.orders", "shop.pricing"), imports)
        self.assertIn(("shop.orders", "shop.inventory"), imports)
        self.assertIn(("shop.checkout", "shop.orders"), imports)

    def test_inherits_edge(self):
        inherits = self.edge_set("INHERITS")
        self.assertIn(("shop.models.ExpressOrder", "shop.models.Order"), inherits)

    def test_contains_edges(self):
        contains = self.edge_set("CONTAINS")
        self.assertIn(("shop.models", "shop.models.Order"), contains)
        self.assertIn(("shop.models.Order", "shop.models.Order.subtotal"), contains)


if __name__ == "__main__":
    unittest.main()
