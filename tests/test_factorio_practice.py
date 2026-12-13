import json
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools.factorio_practice import MAX_RECEIPT_BYTES, inspect_receipt
from tools import verify_factorio_integration as integration


def completion(activity_id, mod_version):
    return {
        "schema": "schoolops.factorio.practice.v1",
        "activity_id": activity_id,
        "mod_version": mod_version,
        "result": "completed",
    }


SMELTING = completion("L-FACTORIO-SMELTING-01", "0.2.0")
CURRENT_SMELTING = completion("L-FACTORIO-SMELTING-01", "0.3.0")
RATIO = completion("L-FACTORIO-RATIO-01", "0.3.0")
SUPPLY = completion("L-FACTORIO-SUPPLY-01", "0.3.0")


class FactorioPracticeTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "receipt.json"

    def test_guided_course_projection_refuses_unsupported_metadata(self):
        from tools import factorio_practice as practice
        import copy
        root = self.path.parent / "course"
        target = root / practice.COURSE_PATH
        target.parent.mkdir(parents=True)
        original = practice.load_guided_course()
        target.write_text(json.dumps(original), encoding="utf-8")
        self.assertEqual(practice.guided_course_lua(root), practice.guided_course_lua())
        self.assertIn('runtime_key = "supply"', practice.guided_course_lua(root))
        variants = []
        for field, value in (("status", "approved"), ("content_kind", "provider_export")):
            variants.append(dict(original, **{field: value}))
        variants.append(dict(original, provider_reuse_authorized=True))
        variants.append(dict(original, steps=list(reversed(original["steps"]))))
        changed = copy.deepcopy(original)
        changed["steps"][2]["requires"] = []
        variants.append(changed)
        changed = copy.deepcopy(original)
        changed["steps"][0]["runtime_key"] = "unknown"
        variants.append(changed)
        for variant in variants:
            target.write_text(json.dumps(variant), encoding="utf-8")
            with self.assertRaises(ValueError):
                practice.guided_course_lua(root)
        target.write_text('{"status":"draft","status":"draft"}', encoding="utf-8")
        with self.assertRaises(ValueError):
            practice.guided_course_lua(root)

    def test_ordinary_supply_contract_and_exact_projection(self):
        from tools import factorio_practice as practice
        from tools import verify_factorio_integration as integration
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            course_path = root / practice.COURSE_PATH
            course_path.parent.mkdir(parents=True)
            course_path.write_text(json.dumps(practice.load_guided_course()), encoding="utf-8")
            target = root / practice.ORDINARY_SUPPLY_PATH
            spec = practice.load_ordinary_supply()
            target.write_text(json.dumps(spec), encoding="utf-8")
            valid = practice.ordinary_supply_lua(root) + "\n"
            self.assertEqual(valid, practice.ordinary_supply_lua() + "\n")
            for field, value in (("status", "approved"), ("count", 18), ("reserve", 4),
                                 ("activity", "invented"), ("per_crate", 4.0),
                                 ("roles", ["furnace", "crate1", "crate1", "crate3", "reserve"]),
                                 ("correct_arithmetic", 1)):
                bad = dict(spec, **{field: value})
                target.write_text(json.dumps(bad), encoding="utf-8")
                with self.assertRaises(ValueError):
                    practice.ordinary_supply_lua(root)
            for bad in (dict(spec, provider_reuse_approved=True),
                        dict(spec, learner_record_write=True)):
                target.write_text(json.dumps(bad), encoding="utf-8")
                with self.assertRaises(ValueError):
                    practice.ordinary_supply_lua(root)
            target.write_text(json.dumps(spec)[:-1] + ', "status": "draft"}', encoding="utf-8")
            with self.assertRaises(ValueError):
                practice.ordinary_supply_lua(root)
            source = root / "mods/learning-lab/factory_contract.lua"
            source.parent.mkdir(parents=True)
            source.write_text(valid, encoding="utf-8")
            integration.verify_ordinary_supply_projection(root)
            for malformed in (valid.replace("reserve = 5", "reserve = 4"),
                              valid + valid, valid[:-1], valid.replace("BEGIN", "END")):
                source.write_text(malformed, encoding="utf-8")
                with self.assertRaises(integration.IntegrationError):
                    integration.verify_ordinary_supply_projection(root)

    def test_throughput_extension_is_original_and_exact(self):
        from tools import factorio_practice as practice
        root = self.path.parent / "throughput"
        for path, value in ((practice.COURSE_PATH, practice.load_guided_course()),
                            (practice.ORDINARY_SUPPLY_PATH, practice.load_ordinary_supply()),
                            (practice.THROUGHPUT_PATH, practice.load_throughput())):
            target = root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(value), encoding="utf-8")
        target = root / practice.THROUGHPUT_PATH
        self.assertEqual(practice.throughput_lua(root), practice.throughput_lua())
        spec = practice.load_throughput()
        for field, value in (("status", "approved"), ("min_ticks", 0), ("max_ticks", 3600.0),
                             ("prerequisite_activity", "invented"), ("correct", True),
                             ("choices", ["click to win"]), ("provider_reuse_approved", True),
                             ("learner_record_write", True)):
            with self.subTest(field=field):
                target.write_text(json.dumps(dict(spec, **{field: value})), encoding="utf-8")
                with self.assertRaises(ValueError):
                    practice.throughput_lua(root)
        target.write_text(json.dumps(spec)[:-1] + ', "status": "draft"}', encoding="utf-8")
        with self.assertRaises(ValueError):
            practice.throughput_lua(root)

    def test_ratio_material_contract_refuses_substitution_and_authority_promotion(self):
        from tools import factorio_practice as practice
        root = self.path.parent / "ratio-contract"
        course_path = root / practice.COURSE_PATH
        course_path.parent.mkdir(parents=True)
        course = practice.load_guided_course()
        course_path.write_text(json.dumps(course), encoding="utf-8")
        target = root / practice.RATIO_MATERIAL_PATH
        spec = practice.load_ratio_material()
        target.write_text(json.dumps(spec), encoding="utf-8")
        self.assertEqual(practice.ratio_material_lua(root), practice.ratio_material_lua())
        self.assertIn('policy = "observed-two-furnace-output-v1"', practice.ratio_material_lua(root))
        self.assertIn("iron_batch = 15", practice.ratio_material_lua(root))
        for field, value in (
            ("status", "ready"), ("content_kind", "provider_export"),
            ("prerequisite_activity_id", "L-FACTORIO-SUPPLY-01"),
            ("activity_id", "L-FACTORIO-SUPPLY-01"),
            ("policy", "independent-stock"), ("iron_batch", 6),
            ("copper_batch", 9), ("shipment_total", 14),
            ("reference_copper", 2), ("raw_furnaces", True),
            ("raw_furnaces", 1.0), ("raw_burner_inserters", 0),
            ("evidence", "verified_mastery"),
        ):
            with self.subTest(field=field, value=value):
                target.write_text(json.dumps(dict(spec, **{field: value})), encoding="utf-8")
                with self.assertRaises(ValueError):
                    practice.ratio_material_lua(root)
        for bad in (dict(spec, provider_reuse_approved=True),
                    {k: v for k, v in spec.items() if k != "policy"}):
            target.write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaises(ValueError):
                practice.ratio_material_lua(root)
        target.write_text(json.dumps(spec)[:-1] + ', "status": "draft"}', encoding="utf-8")
        with self.assertRaises(ValueError):
            practice.ratio_material_lua(root)
        target.write_text(json.dumps(spec), encoding="utf-8")
        course["steps"][1]["requires"] = []
        course_path.write_text(json.dumps(course), encoding="utf-8")
        with self.assertRaises(ValueError):
            practice.ratio_material_lua(root)

    def test_registered_receipts_return_only_draft_practice_claims(self):
        cases = (
            (SMELTING, "R-FACTORIO-001", "curriculum/pilots/factorio/README.md"),
            (CURRENT_SMELTING, "R-FACTORIO-001", "curriculum/pilots/factorio/README.md"),
            (RATIO, "R-FACTORIO-002", "curriculum/pilots/factorio/ratio-loading-bay/README.md"),
            (SUPPLY, "R-FACTORIO-003", "curriculum/pilots/factorio/factory-supply-order/README.md"),
        )
        for receipt, resource_id, record in cases:
            with self.subTest(activity=receipt["activity_id"]):
                self.path.write_text(json.dumps(receipt, sort_keys=True), encoding="utf-8")
                self.assertEqual(inspect_receipt(self.path), {
                    "schoolops_record": record,
                    "resource_id": resource_id,
                    "activity_id": receipt["activity_id"],
                    "material_status": "draft",
                    "evidence": "unverified_practice_completion_claim",
                })

    def test_receipt_fields_are_exact_for_each_activity(self):
        for receipt in (SMELTING, CURRENT_SMELTING, RATIO, SUPPLY):
            missing_result = receipt.copy()
            del missing_result["result"]
            invalid = {
                "unregistered activity/version pair": completion("L-FACTORIO-RATIO-01", "0.2.0"),
                "unsupported prior version": dict(receipt, mod_version="0.1.0"),
                "arbitrary version": dict(receipt, mod_version="9.9.9"),
                "unknown activity": dict(receipt, activity_id="L-FACTORIO-UNKNOWN-01"),
                "learner identity": dict(receipt, learner_id="unknown"),
                "player name": dict(receipt, player_name="Example"),
                "wrong schema": dict(receipt, schema="schoolops.factorio.practice.v2"),
                "wrong result": dict(receipt, result="started"),
                "wrong value type": dict(receipt, mod_version=3),
                "missing result": missing_result,
            }
            for reason, payload in invalid.items():
                with self.subTest(activity=receipt["activity_id"], reason=reason):
                    self.path.write_text(json.dumps(payload), encoding="utf-8")
                    with self.assertRaises(ValueError):
                        inspect_receipt(self.path)

    def test_duplicate_fields_are_rejected_even_with_matching_values(self):
        for receipt in (SMELTING, CURRENT_SMELTING, RATIO, SUPPLY):
            for field, value in receipt.items():
                with self.subTest(activity=receipt["activity_id"], field=field):
                    duplicate = json.dumps(receipt)[:-1] + ", " + json.dumps({field: value})[1:]
                    self.path.write_text(duplicate, encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, "duplicate JSON field"):
                        inspect_receipt(self.path)

    def test_receipt_byte_limit(self):
        for receipt in (SMELTING, CURRENT_SMELTING, RATIO, SUPPLY):
            with self.subTest(activity=receipt["activity_id"]):
                at_limit = json.dumps(receipt).encode("utf-8").ljust(MAX_RECEIPT_BYTES)
                self.path.write_bytes(at_limit)
                self.assertEqual(inspect_receipt(self.path)["activity_id"], receipt["activity_id"])
                self.path.write_bytes(at_limit + b" ")
                with self.assertRaisesRegex(ValueError, "too large"):
                    inspect_receipt(self.path)

    def test_malformed_and_non_object_receipts_are_rejected(self):
        for payload in (b"", b"{", b"null", b"[]", b'"text"', b"42", b"\xff",
                        json.dumps(RATIO).encode("utf-8") + b" {}"):
            with self.subTest(payload=payload):
                self.path.write_bytes(payload)
                with self.assertRaises(ValueError):
                    inspect_receipt(self.path)

    def test_factory_supply_catalog_is_draft_and_not_world_proof(self):
        record = Path(__file__).resolve().parents[1] / (
            "curriculum/pilots/factorio/factory-supply-order/activity.json")
        metadata = json.loads(record.read_text(encoding="utf-8"))
        self.assertEqual(set(metadata), {"status", "resource_id", "expected_receipt"})
        self.assertEqual(metadata["status"], "draft")
        self.assertEqual(metadata["expected_receipt"], SUPPLY)
        self.path.write_text(json.dumps(SUPPLY), encoding="utf-8")
        result = inspect_receipt(self.path)
        self.assertEqual(result["evidence"], "unverified_practice_completion_claim")
        self.assertEqual(result["material_status"], "draft")
        self.assertEqual(result["resource_id"], "R-FACTORIO-003")

    def test_cli_rejects_an_identity_field_without_echoing_its_value(self):
        self.path.write_text(json.dumps(dict(RATIO, learner_id="synthetic-private-id")),
                             encoding="utf-8")
        script = Path(__file__).resolve().parents[1] / "tools/factorio_practice.py"
        result = subprocess.run([sys.executable, str(script), str(self.path)],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("Invalid or unreadable practice receipt", result.stderr)
        self.assertNotIn("synthetic-private-id", result.stderr)


    def test_known_catalog_metadata_is_not_its_own_authorization(self):
        # Synthetic catalog mutations, not game execution or provider content.
        from tools import factorio_practice as practice

        root = self.path.parent / "isolated-catalogs"
        for directory in practice.REGISTERED_ACTIVITIES:
            target = root / directory / "activity.json"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((practice.REPO_ROOT / directory / "activity.json").read_bytes())

        entries = (
            (practice.PILOT_ROOT, CURRENT_SMELTING),
            (practice.PILOT_ROOT / "ratio-loading-bay", RATIO),
            (practice.PILOT_ROOT / "factory-supply-order", SUPPLY),
        )
        with mock.patch.object(practice, "REPO_ROOT", root):
            for directory, receipt in entries:
                with self.subTest(activity=receipt["activity_id"]):
                    self.path.write_text(json.dumps(receipt), encoding="utf-8")
                    catalog = root / directory / "activity.json"
                    original = catalog.read_bytes()
                    self.assertEqual(inspect_receipt(self.path)["material_status"], "draft")
                    changed = json.loads(original)
                    changed["status"] = "approved"
                    catalog.write_text(json.dumps(changed), encoding="utf-8")
                    with self.assertRaises(ValueError):
                        inspect_receipt(self.path)
                    catalog.write_bytes(original)

            # All known metadata is validated even when the receipt names
            # another activity. Catalogs are never self-approving manifests.
            catalog = root / practice.PILOT_ROOT / "factory-supply-order" / "activity.json"
            original = json.loads(catalog.read_text(encoding="utf-8"))
            self.path.write_text(json.dumps(CURRENT_SMELTING), encoding="utf-8")
            catalog.write_text(json.dumps(dict(original, status="approved")), encoding="utf-8")
            with self.assertRaises(ValueError):
                inspect_receipt(self.path)
            catalog.write_text(json.dumps(original), encoding="utf-8")

            self.path.write_text(json.dumps(SUPPLY), encoding="utf-8")
            variants = {
                "provider-rights self-assertion": dict(original, provider_reuse_authorized=True),
                "extra receipt version": dict(original, additional_expected_receipts=[
                    completion("L-FACTORIO-SUPPLY-01", "0.4.0")]),
                "resource swap": dict(original, resource_id="R-FACTORIO-002"),
                "receipt schema swap": dict(original, expected_receipt=dict(
                    SUPPLY, schema="schoolops.factorio.practice.v2")),
            }
            for reason, value in variants.items():
                with self.subTest(reason=reason):
                    catalog.write_text(json.dumps(value), encoding="utf-8")
                    with self.assertRaises(ValueError):
                        inspect_receipt(self.path)

            original_bytes = json.dumps(original).encode("utf-8")
            malformed = {
                "duplicate field": original_bytes.replace(
                    b'"status": "draft"', b'"status": "draft", "status": "draft"', 1),
                "duplicate receipt field": original_bytes.replace(
                    b'"activity_id": "L-FACTORIO-SUPPLY-01"',
                    b'"activity_id": "L-FACTORIO-SUPPLY-01", "activity_id": "L-FACTORIO-SUPPLY-01"', 1),
                "non-finite": original_bytes.replace(
                    b'"status": "draft"', b'"status": NaN', 1),
                "not an object": b"[]",
                "invalid encoding": bytes([255]),
                "oversized catalog": b" " * (practice.MAX_CATALOG_BYTES + 1),
            }
            for reason, payload in malformed.items():
                with self.subTest(reason=reason):
                    catalog.write_bytes(payload)
                    with self.assertRaises(ValueError):
                        inspect_receipt(self.path)


class FactorioIntegrationConsumerTest(unittest.TestCase):
    """Synthetic report-consumer tests; these do not run or simulate the game."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.checkout = self.root / "factorio"
        self.producer = self.root / "producer"
        self.checkout.mkdir()
        self.producer.mkdir()
        for relative in integration.CORE_SOURCE_PATHS:
            path = self.checkout / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("synthetic report-consumer fixture\n", encoding="utf-8")
        self.hashes = {relative: integration.sha256(self.checkout / relative)
                       for relative in sorted(integration.CORE_SOURCE_PATHS)}
        self.lock = {
            "schema": "schoolops.factorio.integration-lock.v1",
            "repository": "larsbx/factorio-mods", "revision": None,
            "source_status": "pending_publication_unverified",
            "factorio_version": "2.0.77", "mod_version": "0.3.0",
            "factorio_archive_sha256": integration.FACTORIO_ARCHIVE_SHA256,
            "producer_schema": "schoolops.factorio.acceptance.v1", "source_hashes": {},
        }
        self.lock_path = self.root / "lock.json"
        self.lock_path.write_text(json.dumps(self.lock), encoding="utf-8")
        self.identity = {"revision": None, "dirty": None, "mode": "local_snapshot"}
        artifacts = {"receipts": {}}
        for name, (relative, activity, _) in integration.RECEIPTS.items():
            path = self.producer / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(completion(activity, "0.3.0")), encoding="utf-8")
            artifacts["receipts"][name] = {"path": relative, "sha256": integration.sha256(path)}
        package = self.producer / "learning-lab_0.3.0.zip"
        package.write_bytes(b"synthetic package fixture, not a mod ZIP")
        artifacts["package"] = {"path": package.name, "sha256": integration.sha256(package)}
        self.report = {
            "schema": "schoolops.factorio.acceptance.v1", "status": "passed",
            "scope": "headless_software_acceptance", "material_status": "draft",
            "receipt_evidence": "unverified_practice_completion_claim",
            "source_revision": None, "source_dirty": None, "source_mode": "local_snapshot",
            "source_hashes": self.hashes,
            "engine": {"version": "2.0.77", "execution": "actual_headless",
                       "binary_sha256": "1" * 64, "provisioning": "official_sha256_archive",
                       "archive_sha256": integration.FACTORIO_ARCHIVE_SHA256},
            "checks": {name: {"status": "passed", "evidence": "synthetic parser fixture"}
                       for name in integration.REQUIRED_CHECKS},
            "artifacts": artifacts,
        }
        for name in ("desktop_gui", "connected_multiplayer"):
            self.report["checks"][name] = {"status": "not_run", "evidence": "outside headless scope"}
        self.report["checks"]["gui_handler_model"]["kind"] = "simulated_lua"
        self.write_report()

    def write_report(self):
        (self.producer / "report.json").write_text(json.dumps(self.report), encoding="utf-8")

    def validate(self):
        # Report/artifact bytes are synthetic test fixtures. The real SchoolOps
        # inspector runs here; game production is a separate acceptance step.
        return integration.validate_producer(self.producer, self.checkout, self.lock, self.identity,
                                             allow_local_source=True)

    def test_complete_report_parser_preserves_unsigned_claim_classification(self):
        result = self.validate()
        self.assertEqual(set(result["receipts"]), {"smelting", "ratio"})
        for record in result["receipts"].values():
            self.assertEqual(record["inspection"]["evidence"], "unverified_practice_completion_claim")
            self.assertEqual(record["inspection"]["material_status"], "draft")

    def test_candidate_supply_requires_engine_gates_and_exact_exported_bytes(self):
        # These are fictional files in a local parser fixture, never engine proof.
        for relative in integration.SUPPLY_SOURCE_PATHS:
            source = self.checkout / relative
            source.parent.mkdir(parents=True, exist_ok=True)
            source.write_text("synthetic supply source fixture\n", encoding="utf-8")
            self.report["source_hashes"][relative] = integration.sha256(source)
        payload = self.producer / "receipts/factory-supply-order.json"
        payload.write_text(json.dumps(SUPPLY), encoding="utf-8")
        self.report["artifacts"]["receipts"]["supply_unregistered"] = {
            "path": "receipts/factory-supply-order.json",
            "sha256": integration.sha256(payload),
        }
        for name in ("real_engine_supply", "supply_reload_active",
                     "supply_reload_complete", "supply_reissue_guard",
                     "supply_blocked_preflight", "supply_station_identity", "supply_station_reload",
                     "supply_reload_content_binding", "supply_checkpoint_revalidation",
                     "supply_answer_key_binding",
                     "supply_prompt_station_binding", "supply_objective_progression",
                     "guided_course_prefix", "guided_course_reload", "ratio_checkpoint_revalidation",
                     "production_fed_supply", "production_fed_supply_reload",
                     "actual_supply_receipt"):
            self.report["checks"][name] = {"status": "passed", "evidence": "synthetic parser fixture"}
        self.write_report()
        verified = self.validate()
        self.assertEqual(set(verified["receipts"]), {"smelting", "ratio", "supply_candidate"})
        self.assertEqual(verified["receipts"]["supply_candidate"]["inspection"]["evidence"],
                         "unverified_practice_completion_claim")
        missing_source = "mods/learning-lab/supply_order.lua"
        saved_digest = self.report["source_hashes"].pop(missing_source)
        self.write_report()
        with self.assertRaisesRegex(integration.IntegrationError, "lacks source-bound"):
            self.validate()
        self.report["source_hashes"][missing_source] = saved_digest
        physical_source = self.checkout / missing_source
        physical_source.write_text("tampered synthetic supply implementation\n", encoding="utf-8")
        self.write_report()
        with self.assertRaises(integration.IntegrationError):
            self.validate()
        physical_source.write_text("synthetic supply source fixture\n", encoding="utf-8")
        self.report["checks"]["supply_reload_complete"]["status"] = "not_run"
        self.write_report()
        with self.assertRaises(integration.IntegrationError):
            self.validate()
        self.report["checks"]["supply_reload_complete"]["status"] = "passed"
        self.report["checks"]["supply_reissue_guard"]["status"] = "not_run"
        self.write_report()
        with self.assertRaises(integration.IntegrationError):
            self.validate()
        self.report["checks"]["supply_reissue_guard"]["status"] = "passed"
        for name in ("supply_blocked_preflight", "supply_station_identity",
                     "supply_station_reload", "supply_reload_content_binding",
                     "supply_checkpoint_revalidation", "supply_answer_key_binding",
                     "supply_prompt_station_binding", "supply_objective_progression",
                     "guided_course_prefix", "guided_course_reload", "ratio_checkpoint_revalidation",
                     "production_fed_supply", "production_fed_supply_reload"):
            with self.subTest(gate=name):
                self.report["checks"][name]["status"] = "not_run"
                self.write_report()
                with self.assertRaises(integration.IntegrationError):
                    self.validate()
                self.report["checks"][name]["status"] = "passed"
                self.write_report()
                saved = self.report["checks"].pop(name)
                self.write_report()
                with self.assertRaises(integration.IntegrationError):
                    self.validate()
                self.report["checks"][name] = saved
        for name in ("supply_checkpoint_revalidation", "supply_answer_key_binding",
                     "supply_prompt_station_binding", "supply_objective_progression",
                     "guided_course_prefix", "guided_course_reload", "ratio_checkpoint_revalidation",
                     "production_fed_supply", "production_fed_supply_reload"):
            gate = self.report["checks"][name]
            for evidence in ("", None, 0):
                with self.subTest(gate=name, evidence=evidence):
                    gate["evidence"] = evidence
                    self.write_report()
                    with self.assertRaisesRegex(integration.IntegrationError,
                                                "candidate supply engine gate did not pass: " + name):
                        self.validate()
            gate["evidence"] = "synthetic parser fixture"
        self.write_report()
        self.assertIn("supply_candidate", self.validate()["receipts"])
        payload.write_text(json.dumps(dict(SUPPLY, learner_id="private-value")), encoding="utf-8")
        self.report["artifacts"]["receipts"]["supply_unregistered"]["sha256"] = integration.sha256(payload)
        self.write_report()
        with self.assertRaises(integration.IntegrationError):
            self.validate()

    def test_pinned_supply_receipt_omission_is_not_baseline_success(self):
        # Synthetic parser fixture: this is deliberately not Factorio execution.
        # A source-bound pinned supply producer may not silently downgrade to
        # the older two-receipt baseline when its supply artifact disappears.
        for relative in integration.SUPPLY_SOURCE_PATHS:
            source = self.checkout / relative
            source.parent.mkdir(parents=True, exist_ok=True)
            source.write_text("synthetic supply source fixture\\n", encoding="utf-8")
            self.report["source_hashes"][relative] = integration.sha256(source)
        self.lock["source_hashes"] = dict(self.report["source_hashes"])
        self.write_report()
        self.assertEqual(set(self.validate()["receipts"]), {"smelting", "ratio"})
        with self.assertRaisesRegex(integration.IntegrationError,
                                    "pinned supply producer receipt is missing"):
            integration.validate_producer(self.producer, self.checkout, self.lock,
                                          self.identity, allow_local_source=False)

    def test_every_required_engine_gate_must_be_present_and_passed(self):
        original = json.loads(json.dumps(self.report))
        for name in integration.REQUIRED_CHECKS:
            for status in ("failed", "not_run", "skipped", True, None):
                with self.subTest(name=name, status=status):
                    self.report = json.loads(json.dumps(original))
                    self.report["checks"][name]["status"] = status
                    self.write_report()
                    with self.assertRaises(integration.IntegrationError):
                        self.validate()
            self.report = json.loads(json.dumps(original))
            del self.report["checks"][name]
            self.write_report()
            with self.assertRaises(integration.IntegrationError):
                self.validate()

    def test_producer_stability_and_receipt_file_gates_need_real_evidence(self):
        # Report-parser negative controls only, not a game-engine simulation.
        # New reverse acceptance must refuse a forged green status if producer
        # self-tests, disk-written receipt checks, or source-stability evidence
        # was omitted even while the two baseline receipts are present.
        for gate in ("tooling_tests", "actual_receipt_files", "source_unchanged"):
            self.assertIn(gate, integration.REQUIRED_CHECKS)
            for evidence in ("", None, 0):
                with self.subTest(gate=gate, evidence=evidence):
                    self.report["checks"][gate]["evidence"] = evidence
                    self.write_report()
                    with self.assertRaisesRegex(integration.IntegrationError,
                                                "required producer check did not pass"):
                        self.validate()
            self.report["checks"][gate]["evidence"] = "synthetic parser fixture"
        self.write_report()
        self.assertEqual(set(self.validate()["receipts"]), {"smelting", "ratio"})

    def test_pinned_reverse_requires_official_archive_not_just_binary_version(self):
        # This synthetic report intentionally does not establish game execution.
        # The local development mode can inspect an explicitly supplied binary,
        # but a pinned acceptance verdict must have the official archive proof.
        engine = self.report["engine"]
        engine["provisioning"] = "explicit_local_binary"
        engine["archive_sha256"] = None
        self.write_report()
        self.assertIn("smelting", self.validate()["receipts"])
        self.lock["source_hashes"] = self.hashes
        with self.assertRaisesRegex(integration.IntegrationError, "official Factorio archive"):
            integration.validate_producer(self.producer, self.checkout, self.lock,
                                          self.identity, allow_local_source=False)

    def test_reverse_guided_course_projection_refuses_substitution_before_engine(self):
        from tools import factorio_practice as practice

        ui = self.checkout / "mods/learning-lab/ui.lua"
        valid = practice.guided_course_lua() + "\n"
        ui.write_text("-- synthetic prefix\n" + valid + "-- suffix\n", encoding="utf-8")
        integration.verify_guided_course_projection(self.checkout)
        for malformed in (valid.replace('runtime_key = "supply"', 'runtime_key = "ratio"'),
                          valid.replace('requires = {"L-FACTORIO-RATIO-01"}', 'requires = {}'),
                          valid + valid, valid.split("-- END")[0],
                          "-- END SCHOOLOPS GUIDED COURSE\n" + valid.split("-- END")[0],
                          valid.rstrip("\n")):
            with self.subTest(malformed=malformed):
                ui.write_text(malformed, encoding="utf-8")
                with self.assertRaises(integration.IntegrationError):
                    integration.verify_guided_course_projection(self.checkout)
        self.lock_path.write_text(json.dumps(dict(self.lock, guided_course_projection="required")),
                                  encoding="utf-8")
        with mock.patch.object(integration, "invoke_producer") as producer:
            report = integration.run_integration(self.checkout, self.root / "bad-course",
                                                 allow_local_source=True, lock_path=self.lock_path)
        self.assertEqual(report["status"], "failed")
        self.assertEqual(report["checks"]["guided_course_contract"], "failed")
        self.assertEqual(report["checks"]["producer_execution"], "not_run")
        producer.assert_not_called()

    def _stage_ratio_review_sources(self):
        # Synthetic parser fixture, not an engine claim or a published lock.
        for relative in integration.RATIO_MATERIAL_SOURCE_PATHS | integration.SUPPLY_SOURCE_PATHS:
            source = self.checkout / relative
            source.parent.mkdir(parents=True, exist_ok=True)
            if not source.exists():
                source.write_text("synthetic ratio material review fixture\n", encoding="utf-8")
        self.hashes = {p.relative_to(self.checkout).as_posix(): integration.sha256(p)
                       for p in self.checkout.rglob("*") if p.is_file()}
        self.report["source_hashes"] = dict(self.hashes)
        self.lock.update(source_hashes=dict(self.hashes),
                         guided_course_projection="required", ratio_material_projection="required")
        self.lock_path.write_text(json.dumps(self.lock), encoding="utf-8")

    def test_ratio_review_lock_requires_model_sources_and_immutable_policy(self):
        self._stage_ratio_review_sources()
        self.assertEqual(integration.load_lock(self.lock_path, allow_local_source=True)
                         ["ratio_material_projection"], "required")
        self.assertEqual(integration.verify_source(self.checkout, self.lock, allow_local_source=True),
                         self.identity)
        bad = dict(self.lock, ratio_material_projection="optional")
        self.lock_path.write_text(json.dumps(bad), encoding="utf-8")
        with self.assertRaises(integration.IntegrationError):
            integration.load_lock(self.lock_path, allow_local_source=True)
        hashes = dict(self.hashes)
        hashes.pop("tests/ratio-material.smt2")
        self.lock_path.write_text(json.dumps(dict(self.lock, source_hashes=hashes)), encoding="utf-8")
        with self.assertRaises(integration.IntegrationError):
            integration.load_lock(self.lock_path, allow_local_source=True)
        legacy = dict(self.lock, revision="a" * 40, source_status="pinned")
        del legacy["ratio_material_projection"]
        self.lock_path.write_text(json.dumps(legacy), encoding="utf-8")
        with self.assertRaisesRegex(integration.IntegrationError, "requires its material contract"):
            integration.load_lock(self.lock_path)

    def test_reverse_ratio_material_projection_refuses_substitution_before_engine(self):
        from tools import factorio_practice as practice
        source = self.checkout / "mods/learning-lab/ratio_bay.lua"
        valid = practice.ratio_material_lua() + "\n"
        source.write_text("-- synthetic prefix\n" + valid, encoding="utf-8")
        integration.verify_ratio_material_projection(self.checkout)
        for malformed in (valid.replace("iron_batch = 15", "iron_batch = 16"),
                          valid.replace("raw_burner_inserters = 1", "raw_burner_inserters = 0"),
                          valid.replace("observed-two-furnace-output-v1", "independent-stock"),
                          valid + valid, valid.split("-- END")[0], valid.rstrip("\n"),
                          "prefix " + valid):
            with self.subTest(malformed=malformed):
                source.write_text(malformed, encoding="utf-8")
                with self.assertRaises(integration.IntegrationError):
                    integration.verify_ratio_material_projection(self.checkout)
        (self.checkout / "mods/learning-lab/ui.lua").write_text(
            practice.guided_course_lua() + "\n", encoding="utf-8")
        self._stage_ratio_review_sources()
        with mock.patch.object(integration, "invoke_producer") as producer:
            report = integration.run_integration(self.checkout, self.root / "bad-ratio-material",
                                                 allow_local_source=True, lock_path=self.lock_path)
        self.assertEqual(report["status"], "failed")
        self.assertEqual(report["checks"]["guided_course_contract"], "passed")
        self.assertEqual(report["checks"]["ratio_material_contract"], "failed")
        self.assertEqual(report["checks"]["producer_execution"], "not_run")
        producer.assert_not_called()

    def test_ratio_material_projection_rechecked_after_producer(self):
        from tools import factorio_practice as practice
        source = self.checkout / "mods/learning-lab/ratio_bay.lua"
        valid = practice.ratio_material_lua() + "\n"
        source.write_text(valid, encoding="utf-8")
        (self.checkout / "mods/learning-lab/ui.lua").write_text(
            practice.guided_course_lua() + "\n", encoding="utf-8")
        self._stage_ratio_review_sources()
        def mutate(*args):
            source.write_text(valid.replace("copper_batch = 15", "copper_batch = 14"), encoding="utf-8")
        with mock.patch.object(integration, "invoke_producer", side_effect=mutate), \
             mock.patch.object(integration, "validate_producer") as validator:
            report = integration.run_integration(self.checkout, self.root / "mutated-ratio-material",
                                                 allow_local_source=True, lock_path=self.lock_path)
        self.assertEqual(report["status"], "failed")
        self.assertEqual(report["checks"]["ratio_material_contract"], "failed")
        self.assertEqual(report["checks"]["receipt_compatibility"], "not_run")
        validator.assert_not_called()

    def test_new_ratio_gates_are_required_in_addition_to_production_fed_supply(self):
        self._stage_ratio_review_sources()
        for name in integration.RATIO_REQUIRED_CHECKS:
            self.report["checks"][name] = {"status": "passed", "evidence": "synthetic parser fixture"}
        self.report["checks"]["ratio_formal_model"]["kind"] = "smt_lia"
        self.report["checks"]["ratio_material_lua_model"]["kind"] = "simulated_lua"
        self.write_report()
        with self.assertRaisesRegex(integration.IntegrationError, "supply producer receipt is missing"):
            self.validate()
        payload = self.producer / "receipts/factory-supply-order.json"
        payload.write_text(json.dumps(SUPPLY), encoding="utf-8")
        self.report["artifacts"]["receipts"]["supply_unregistered"] = {
            "path": "receipts/factory-supply-order.json", "sha256": integration.sha256(payload)}
        for name in ("real_engine_supply", "supply_reload_active", "supply_reload_complete",
                     "supply_reissue_guard", "supply_blocked_preflight", "supply_station_identity",
                     "supply_station_reload", "supply_reload_content_binding", "supply_checkpoint_revalidation",
                     "supply_answer_key_binding", "supply_prompt_station_binding", "supply_objective_progression",
                     "guided_course_prefix", "guided_course_reload", "ratio_checkpoint_revalidation",
                     "production_fed_supply", "production_fed_supply_reload", "actual_supply_receipt"):
            self.report["checks"][name] = {"status": "passed", "evidence": "synthetic parser fixture"}
        self.write_report()
        self.assertEqual(set(self.validate()["receipts"]), {"smelting", "ratio", "supply_candidate"})
        for name in integration.RATIO_REQUIRED_CHECKS:
            saved = self.report["checks"].pop(name)
            self.write_report()
            with self.subTest(gate=name), self.assertRaisesRegex(integration.IntegrationError, "ratio material gate"):
                self.validate()
            self.report["checks"][name] = saved
            for key, value in (("status", "not_run"), ("evidence", ""), ("evidence", None), ("evidence", 0)):
                old = saved[key]
                saved[key] = value
                self.write_report()
                with self.subTest(gate=name, key=key, value=value), self.assertRaises(integration.IntegrationError):
                    self.validate()
                saved[key] = old
        self.report["checks"]["ratio_formal_model"]["kind"] = "actual_headless"
        self.write_report()
        with self.assertRaisesRegex(integration.IntegrationError, "SMT model"):
            self.validate()
        self.report["checks"]["ratio_formal_model"]["kind"] = "smt_lia"
        self.report["checks"]["production_fed_supply"]["status"] = "not_run"
        self.write_report()
        with self.assertRaisesRegex(integration.IntegrationError, "candidate supply engine gate"):
            self.validate()

    def test_ordinary_supply_gates_fail_closed(self):
        # Synthetic parser fixture only; no claim of engine execution.
        source = self.checkout / integration.ORDINARY_SOURCE_PATH
        source.write_text("synthetic ordinary supply source\n", encoding="utf-8")
        self.report["source_hashes"][integration.ORDINARY_SOURCE_PATH] = integration.sha256(source)
        for name in integration.ORDINARY_REQUIRED_CHECKS:
            self.report["checks"][name] = {"status": "passed", "evidence": "synthetic fixture"}
        self.write_report()
        for name in integration.ORDINARY_REQUIRED_CHECKS:
            saved = self.report["checks"].pop(name)
            self.write_report()
            with self.subTest(gate=name), self.assertRaisesRegex(integration.IntegrationError, "ordinary supply gate"):
                self.validate()
            self.report["checks"][name] = saved
            for key, value in (("status", "not_run"), ("evidence", ""), ("evidence", None)):
                original = saved[key]
                saved[key] = value
                self.write_report()
                with self.subTest(gate=name, key=key, value=value), self.assertRaisesRegex(integration.IntegrationError, "ordinary supply gate"):
                    self.validate()
                saved[key] = original

    def test_throughput_gates_fail_closed_even_if_both_omitted(self):
        from tools import factorio_practice as practice
        source = self.checkout / integration.ORDINARY_SOURCE_PATH
        source.write_text(practice.throughput_lua() + "\n", encoding="utf-8")
        self.report["source_hashes"][integration.ORDINARY_SOURCE_PATH] = integration.sha256(source)
        for name in integration.ORDINARY_REQUIRED_CHECKS:
            self.report["checks"][name] = {"status": "passed", "evidence": "synthetic fixture"}
        self.write_report()
        with self.assertRaisesRegex(integration.IntegrationError, "throughput gate"):
            self.validate()
        for name in integration.THROUGHPUT_REQUIRED_CHECKS:
            self.report["checks"][name] = {"status": "passed", "evidence": "synthetic fixture"}
        self.write_report()
        self.assertEqual(set(self.validate()["receipts"]), {"smelting", "ratio"})
        for name in integration.THROUGHPUT_REQUIRED_CHECKS:
            saved = self.report["checks"].pop(name)
            self.write_report()
            with self.subTest(gate=name), self.assertRaisesRegex(integration.IntegrationError, "throughput gate"):
                self.validate()
            self.report["checks"][name] = saved
            for key, value in (("status", "not_run"), ("evidence", ""), ("evidence", None), ("evidence", 0)):
                original = saved[key]
                saved[key] = value
                self.write_report()
                with self.subTest(gate=name, key=key), self.assertRaisesRegex(integration.IntegrationError, "throughput gate"):
                    self.validate()
                saved[key] = original

    def test_throughput_projection_refuses_malformed_source_and_missing_policy(self):
        from tools import factorio_practice as practice
        source = self.checkout / integration.ORDINARY_SOURCE_PATH
        valid = practice.throughput_lua() + "\n"
        source.write_text(valid, encoding="utf-8")
        integration.verify_throughput_projection(self.checkout)
        locked = dict(self.lock, source_hashes={integration.ORDINARY_SOURCE_PATH: integration.sha256(source)})
        with self.assertRaisesRegex(integration.IntegrationError, "projection policy"):
            integration.verify_throughput_policy(self.checkout, locked)
        integration.verify_throughput_policy(self.checkout, dict(locked, throughput_projection="required"))
        for malformed in (valid.replace("min_ticks = 600", "min_ticks = 601"),
                          valid + valid, valid[:-1], valid.replace("BEGIN", "END")):
            source.write_text(malformed, encoding="utf-8")
            with self.assertRaises(integration.IntegrationError):
                integration.verify_throughput_projection(self.checkout)

    def test_throughput_lock_requires_ordinary_policy(self):
        self._stage_ratio_review_sources()
        source = self.checkout / integration.ORDINARY_SOURCE_PATH
        source.write_text("synthetic source\n", encoding="utf-8")
        hashes = dict(self.hashes, **{integration.ORDINARY_SOURCE_PATH: integration.sha256(source)})
        locked = dict(self.lock, source_hashes=hashes, revision="a" * 40, source_status="pinned",
                      ordinary_supply_projection="required", throughput_projection="required")
        self.lock_path.write_text(json.dumps(locked), encoding="utf-8")
        self.assertEqual(integration.load_lock(self.lock_path)["throughput_projection"], "required")
        for bad in (dict(locked, throughput_projection="optional"),
                    {k: v for k, v in locked.items() if k != "ordinary_supply_projection"}):
            self.lock_path.write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaises(integration.IntegrationError):
                integration.load_lock(self.lock_path)

    def test_ordinary_supply_lock_requires_policy_and_source(self):
        self._stage_ratio_review_sources()
        source = self.checkout / integration.ORDINARY_SOURCE_PATH
        source.write_text("synthetic ordinary supply source\n", encoding="utf-8")
        hashes = dict(self.hashes, **{integration.ORDINARY_SOURCE_PATH: integration.sha256(source)})
        locked = dict(self.lock, source_hashes=hashes, revision="a" * 40, source_status="pinned",
                      ordinary_supply_projection="required")
        self.lock_path.write_text(json.dumps(locked), encoding="utf-8")
        self.assertEqual(integration.load_lock(self.lock_path)["ordinary_supply_projection"], "required")
        for bad in (dict(locked, ordinary_supply_projection="optional"),
                    dict(locked, source_hashes=self.hashes),
                    {k: v for k, v in locked.items() if k != "ordinary_supply_projection"}):
            self.lock_path.write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaises(integration.IntegrationError):
                integration.load_lock(self.lock_path)

    def test_pinned_reverse_refuses_dirty_schoolops_checkout(self):
        # Source binding must fail before invoking Factorio. No private output
        # from a dirty SchoolOps tree is eligible as exact-revision evidence.
        lock = dict(self.lock, revision="a" * 40, source_status="pinned",
                    source_hashes=self.hashes)
        self.lock_path.write_text(json.dumps(lock), encoding="utf-8")
        dirty = {"revision": "b" * 40, "dirty": True, "mode": "git_checkout"}
        with mock.patch.object(integration, "verify_source", return_value=self.identity), \
             mock.patch.object(integration, "git_identity", return_value=dirty), \
             mock.patch.object(integration, "invoke_producer") as producer:
            report = integration.run_integration(
                self.checkout, self.root / "dirty-schoolops",
                lock_path=self.lock_path)
        self.assertEqual(report["status"], "failed")
        self.assertEqual(report["checks"]["source_binding"], "failed")
        self.assertEqual(report["checks"]["producer_execution"], "not_run")
        producer.assert_not_called()

    def test_pinned_reverse_refuses_schoolops_mutation_during_engine_run(self):
        lock = dict(self.lock, revision="a" * 40, source_status="pinned",
                    source_hashes=self.hashes)
        self.lock_path.write_text(json.dumps(lock), encoding="utf-8")
        clean = {"revision": "b" * 40, "dirty": False, "mode": "git_checkout"}
        changed = dict(clean, dirty=True)
        with mock.patch.object(integration, "verify_source", return_value=self.identity), \
             mock.patch.object(integration, "git_identity",
                               side_effect=[clean, self.identity, changed]), \
             mock.patch.object(integration, "invoke_producer") as producer, \
             mock.patch.object(integration, "validate_producer") as inspector:
            report = integration.run_integration(
                self.checkout, self.root / "mutated-schoolops",
                lock_path=self.lock_path)
        self.assertEqual(report["status"], "failed")
        self.assertEqual(report["checks"]["source_binding"], "passed")
        self.assertEqual(report["checks"]["producer_execution"], "failed")
        producer.assert_called_once()
        inspector.assert_not_called()

    def test_mocked_missing_or_wrong_engine_cannot_be_reported_as_runtime_acceptance(self):
        original = self.report["engine"].copy()
        for mutation in ({"execution": "lua_mock"}, {"version": "2.0.78"},
                         {"binary_sha256": None}, {"archive_sha256": None},
                         {"archive_sha256": "2" * 64},
                         {"private_extra": "synthetic-private-field"},
                         {"provisioning": "unknown"}):
            self.report["engine"] = dict(original, **mutation)
            self.write_report()
            with self.subTest(mutation=mutation), self.assertRaises(integration.IntegrationError):
                self.validate()
        del self.report["engine"]
        self.write_report()
        with self.assertRaises(integration.IntegrationError):
            self.validate()

    def test_no_desktop_multiplayer_or_readiness_promotion(self):
        original = json.loads(json.dumps(self.report))
        for field, value in (("status", "failed"), ("scope", "learner_mastery"),
                             ("material_status", "ready"), ("receipt_evidence", "authenticated")):
            self.report = dict(original, **{field: value})
            self.write_report()
            with self.subTest(field=field), self.assertRaises(integration.IntegrationError):
                self.validate()
        for name in ("desktop_gui", "connected_multiplayer"):
            self.report = json.loads(json.dumps(original))
            self.report["checks"][name]["status"] = "passed"
            self.write_report()
            with self.assertRaises(integration.IntegrationError):
                self.validate()
        self.report = json.loads(json.dumps(original))
        self.report["checks"]["gui_handler_model"]["kind"] = "actual_headless"
        self.write_report()
        with self.assertRaises(integration.IntegrationError):
            self.validate()

    def test_source_claims_and_hashes_must_match_actual_bytes(self):
        self.report["source_revision"] = "a" * 40
        self.write_report()
        with self.assertRaises(integration.IntegrationError):
            self.validate()
        self.report["source_revision"] = None
        self.report["source_hashes"] = {}
        self.write_report()
        with self.assertRaises(integration.IntegrationError):
            self.validate()
        self.report["source_hashes"] = self.hashes
        self.write_report()
        (self.checkout / "tools/verify_learning_lab.py").write_text("changed bytes", encoding="utf-8")
        with self.assertRaises(integration.IntegrationError):
            self.validate()

    def test_receipt_identity_or_changed_version_is_rejected_even_with_updated_artifact_hash(self):
        for name in ("smelting", "ratio"):
            entry = self.report["artifacts"]["receipts"][name]
            path = self.producer / entry["path"]
            original = path.read_bytes()
            for extra in ({"learner_id": "synthetic-private-id"}, {"mod_version": "9.9.9"}):
                payload = dict(json.loads(original), **extra)
                path.write_text(json.dumps(payload), encoding="utf-8")
                entry["sha256"] = integration.sha256(path)
                self.write_report()
                with self.subTest(name=name, extra=extra), self.assertRaises(integration.IntegrationError):
                    self.validate()
            path.write_bytes(original)
            entry["sha256"] = integration.sha256(path)

    def test_report_artifact_paths_and_file_hashes_are_not_trusted(self):
        entry = self.report["artifacts"]["package"]
        original = entry.copy()
        for path in ("../outside.zip", "/tmp/example.zip", "other.zip"):
            entry["path"] = path
            self.write_report()
            with self.assertRaises(integration.IntegrationError):
                self.validate()
        entry.update(original)
        entry["sha256"] = "0" * 64
        self.write_report()
        with self.assertRaises(integration.IntegrationError):
            self.validate()

    def test_symlinked_evidence_and_source_are_rejected(self):
        external = self.root / "external"
        external.write_bytes((self.checkout / "mod.py").read_bytes())
        (self.checkout / "mod.py").unlink()
        (self.checkout / "mod.py").symlink_to(external)
        with self.assertRaises(integration.IntegrationError):
            self.validate()
        for relative in ("../external", "/tmp/example", "a/../external", "a\\b"):
            with self.subTest(relative=relative), self.assertRaises(integration.IntegrationError):
                integration.local_file(self.root, relative)

    def test_pending_lock_requires_explicit_local_source_mode(self):
        with self.assertRaises(integration.IntegrationError):
            integration.load_lock(self.lock_path)
        self.assertIsNone(integration.load_lock(self.lock_path, allow_local_source=True)["revision"])
        with self.assertRaises(integration.IntegrationError):
            integration.verify_source(self.checkout, dict(self.lock, revision="a" * 40))

    def test_pinned_source_checks_actual_git_head_and_untracked_files(self):
        subprocess.run(["git", "init", "-q", str(self.checkout)], check=True)
        subprocess.run(["git", "-C", str(self.checkout), "add", "."], check=True)
        subprocess.run(["git", "-C", str(self.checkout), "-c", "user.name=Synthetic fixture",
                        "-c", "user.email=fixture@example.invalid", "commit", "-qm", "fixture"], check=True)
        identity = integration.git_identity(self.checkout)
        lock = dict(self.lock, revision=identity["revision"], source_hashes=self.hashes, source_status="pinned")
        self.assertEqual(integration.verify_source(self.checkout, lock), identity)
        with self.assertRaises(integration.IntegrationError):
            integration.verify_source(self.checkout, dict(lock, revision="a" * 40))
        (self.checkout / "untracked.lua").write_text("injected runtime fixture", encoding="utf-8")
        with self.assertRaises(integration.IntegrationError):
            integration.verify_source(self.checkout, lock)

    def test_missing_engine_or_failing_producer_is_nonzero_without_reading_receipts(self):
        output = self.root / "failed-run"
        failed = subprocess.CompletedProcess([], 1, b"synthetic-private-stdout", b"synthetic-private-stderr")
        real_run = subprocess.run

        def fail_only_producer(command, **kwargs):
            # Mock the game subprocess, not git rev-parse/status: those are
            # independently checked before and after producer execution.
            if len(command) > 1 and str(command[1]).endswith("verify_learning_lab.py"):
                return failed
            return real_run(command, **kwargs)

        with mock.patch.object(integration.subprocess, "run", side_effect=fail_only_producer), \
             mock.patch.object(integration, "validate_producer") as validator:
            report = integration.run_integration(self.checkout, output, allow_local_source=True,
                                                 lock_path=self.lock_path)
        self.assertEqual(report["status"], "failed")
        self.assertEqual(report["checks"]["producer_execution"], "failed")
        self.assertEqual(report["checks"]["receipt_compatibility"], "not_run")
        validator.assert_not_called()
        public = (output / "report.json").read_text() + (output / "review.md").read_text()
        self.assertNotIn("synthetic-private-stdout", public)
        self.assertNotIn("synthetic-private-stderr", public)
        with mock.patch.object(integration, "run_integration", return_value=report), \
             mock.patch.object(sys, "argv", ["verify_factorio_integration.py", "--factorio-checkout",
                                            str(self.checkout), "--output", str(output)]), \
             mock.patch.object(sys, "stdout", new_callable=io.StringIO):
            self.assertEqual(integration.main(), 1)

    def test_stale_output_is_refused_instead_of_reusing_a_success_report(self):
        before = (self.producer / "report.json").read_bytes()
        with mock.patch.object(integration, "invoke_producer") as invoke:
            with self.assertRaises(integration.IntegrationError):
                integration.run_integration(self.checkout, self.producer, allow_local_source=True,
                                             lock_path=self.lock_path)
        invoke.assert_not_called()
        self.assertEqual((self.producer / "report.json").read_bytes(), before)

    def test_inspection_and_pipeline_leave_learner_records_absent(self):
        self.validate()
        forbidden = {"private", "learner-records", "student-records", "assignments", "grades"}
        self.assertFalse(forbidden.intersection(path.name for path in self.root.rglob("*")))
        # A receipt remains replayable as an unverified claim. Reinspection has
        # no state, identity association, or credit operation.
        path = self.root / "legacy-receipt.json"
        path.write_text(json.dumps(SMELTING), encoding="utf-8")
        self.assertEqual(inspect_receipt(path), inspect_receipt(path))

    def test_duplicate_report_keys_are_rejected(self):
        path = self.producer / "report.json"
        path.write_text(json.dumps(self.report)[:-1] + ', "status": "passed"}', encoding="utf-8")
        with self.assertRaises(ValueError):
            self.validate()

    def test_inspector_output_cannot_add_private_fields_to_integration_evidence(self):
        result = {
            "schoolops_record": "curriculum/pilots/factorio/README.md",
            "resource_id": "R-FACTORIO-001", "activity_id": "L-FACTORIO-SMELTING-01",
            "material_status": "draft", "evidence": "unverified_practice_completion_claim",
            "learner_id": "synthetic-private-extra",
        }
        with mock.patch.object(integration, "inspect_receipt", return_value=result):
            with self.assertRaises(integration.IntegrationError):
                integration.validate_producer(self.producer, self.checkout, self.lock, self.identity,
                                              allow_local_source=True)
