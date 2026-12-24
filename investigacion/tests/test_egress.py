import unittest

from investigacion.egress import (
    EgressAction,
    EgressFilter,
    OutboundPayload,
    PrivateContext,
    RecipeItem,
)


def private_context() -> PrivateContext:
    return PrivateContext(
        company_names=["Acme Foods"],
        brand_names=["VitaBrand"],
        product_names=["Product X"],
        supplier_names=["Supplier Co"],
        recipe=[
            RecipeItem(ingredient="water", quantity="90%"),
            RecipeItem(ingredient="kefir grains", quantity="10%"),
        ],
        process=["hydrate grains", "ferment", "strain"],
    )


class EgressFilterTests(unittest.TestCase):
    def test_general_scientific_question_is_allowed_unchanged(self) -> None:
        payload = OutboundPayload(
            task_id="task-1",
            question="How does temperature affect lactose fermentation?",
            terms=["fermentation", "10.1000/example"],
        )

        decision = EgressFilter(private_context()).evaluate(payload)

        self.assertEqual(decision.action, EgressAction.ALLOW)
        self.assertEqual(decision.payload, payload)
        self.assertEqual(decision.removed_identifiers, [])

    def test_all_private_identifier_categories_are_redacted(self) -> None:
        payload = OutboundPayload(
            task_id="task-1",
            question=(
                "Acme Foods VitaBrand Product X Supplier Co fermentation kinetics"
            ),
            terms=["Acme Foods", "lactose"],
        )

        decision = EgressFilter(private_context()).evaluate(payload)

        self.assertEqual(decision.action, EgressAction.REDACT)
        assert decision.payload is not None
        self.assertEqual(decision.payload.question, "fermentation kinetics")
        self.assertEqual(decision.payload.terms, ["lactose"])
        self.assertEqual(
            set(decision.removed_identifiers),
            {"Acme Foods", "VitaBrand", "Product X", "Supplier Co"},
        )

    def test_identifier_only_payload_is_blocked_when_redaction_leaves_nothing(self) -> None:
        payload = OutboundPayload(task_id="task-1", question="Acme Foods")

        decision = EgressFilter(private_context()).evaluate(payload)

        self.assertEqual(decision.action, EgressAction.BLOCK)
        self.assertIsNone(decision.payload)

    def test_full_recipe_proportions_are_blocked_even_without_names(self) -> None:
        payload = OutboundPayload(
            task_id="task-1",
            recipe=[RecipeItem(quantity="90%"), RecipeItem(quantity="10%")],
        )

        decision = EgressFilter(private_context()).evaluate(payload)

        self.assertEqual(decision.action, EgressAction.BLOCK)
        self.assertIsNone(decision.payload)

    def test_full_ordered_process_is_blocked(self) -> None:
        payload = OutboundPayload(
            task_id="task-1",
            process=["hydrate grains", "ferment", "strain"],
        )

        decision = EgressFilter(private_context()).evaluate(payload)

        self.assertEqual(decision.action, EgressAction.BLOCK)
        self.assertIsNone(decision.payload)

    def test_second_partial_call_that_completes_recipe_is_blocked(self) -> None:
        egress = EgressFilter(private_context())
        first = OutboundPayload(
            task_id="task-1",
            recipe=[RecipeItem(ingredient="water", quantity="90%")],
        )
        second = OutboundPayload(
            task_id="task-1",
            recipe=[RecipeItem(quantity="10%")],
        )

        self.assertEqual(egress.evaluate(first).action, EgressAction.ALLOW)
        decision = egress.evaluate(second)

        self.assertEqual(decision.action, EgressAction.BLOCK)
        self.assertIsNone(decision.payload)

    def test_second_partial_call_that_completes_process_is_blocked(self) -> None:
        egress = EgressFilter(private_context())
        first = OutboundPayload(task_id="task-1", process=["hydrate grains"])
        second = OutboundPayload(task_id="task-1", process=["ferment"])
        third = OutboundPayload(task_id="task-1", process=["strain"])

        self.assertEqual(egress.evaluate(first).action, EgressAction.ALLOW)
        self.assertEqual(egress.evaluate(second).action, EgressAction.ALLOW)
        self.assertEqual(egress.evaluate(third).action, EgressAction.BLOCK)

    def test_question_requiring_private_context_is_escalated(self) -> None:
        payload = OutboundPayload(
            task_id="task-1",
            question="What is the expected yield for this exact recipe?",
            requires_private_context=True,
        )

        decision = EgressFilter(private_context()).evaluate(payload)

        self.assertEqual(decision.action, EgressAction.ESCALATE_INTERNAL_REVIEW)
        self.assertIsNone(decision.payload)

    def test_tracker_is_scoped_per_task_id(self) -> None:
        egress = EgressFilter(private_context())
        water = RecipeItem(ingredient="water", quantity="90%")
        grains = RecipeItem(ingredient="kefir grains", quantity="10%")

        self.assertEqual(
            egress.evaluate(
                OutboundPayload(task_id="task-a", recipe=[water])
            ).action,
            EgressAction.ALLOW,
        )
        self.assertEqual(
            egress.evaluate(
                OutboundPayload(task_id="task-b", recipe=[grains])
            ).action,
            EgressAction.ALLOW,
        )
        self.assertEqual(
            egress.evaluate(
                OutboundPayload(task_id="task-a", recipe=[grains])
            ).action,
            EgressAction.BLOCK,
        )
        self.assertEqual(
            egress.evaluate(
                OutboundPayload(task_id="task-b", recipe=[water])
            ).action,
            EgressAction.BLOCK,
        )

    def test_reset_clears_only_the_requested_task(self) -> None:
        egress = EgressFilter(private_context())
        water = RecipeItem(ingredient="water", quantity="90%")
        grains = RecipeItem(ingredient="kefir grains", quantity="10%")
        egress.evaluate(OutboundPayload(task_id="task-a", recipe=[water]))
        egress.evaluate(OutboundPayload(task_id="task-b", recipe=[water]))

        egress.reset("task-a")

        self.assertEqual(
            egress.evaluate(
                OutboundPayload(task_id="task-a", recipe=[grains])
            ).action,
            EgressAction.ALLOW,
        )
        self.assertEqual(
            egress.evaluate(
                OutboundPayload(task_id="task-b", recipe=[grains])
            ).action,
            EgressAction.BLOCK,
        )

    def test_isolated_operation_and_necessary_interval_are_allowed(self) -> None:
        payload = OutboundPayload(
            task_id="task-1",
            terms=["lactose fermentation"],
            recipe=[RecipeItem(quantity="4-8 hours")],
            process=["ferment"],
        )

        decision = EgressFilter(private_context()).evaluate(payload)

        self.assertEqual(decision.action, EgressAction.ALLOW)
        self.assertEqual(decision.payload, payload)

    def test_full_process_is_blocked_after_identifier_redaction(self) -> None:
        payload = OutboundPayload(
            task_id="task-1",
            process=["Acme Foods hydrate grains", "ferment", "strain"],
        )

        decision = EgressFilter(private_context()).evaluate(payload)

        self.assertEqual(decision.action, EgressAction.BLOCK)
        self.assertIsNone(decision.payload)


if __name__ == "__main__":
    unittest.main()
