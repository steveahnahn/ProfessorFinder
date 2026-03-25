"""Business rule validation for admissions requirements."""

import logging
from datetime import date, datetime
from typing import Dict, List, Optional, Tuple

from ..config import (
    CURRENT_YEAR,
    FEE_MAX,
    FEE_MIN,
    MAX_FUTURE_YEARS,
    SCORE_VALIDITY_MONTHS_DEFAULT,
)

logger = logging.getLogger(__name__)


class ValidationRule:
    """Base class for validation rules."""

    def __init__(self, rule_id: str, description: str, severity: str = "error"):
        self.rule_id = rule_id
        self.description = description
        self.severity = severity  # "error", "warning", "info"

    def validate(self, requirement_set: Dict) -> List[Dict]:
        """
        Validate requirement set against this rule.
        Returns list of validation issues.
        """
        raise NotImplementedError


class TestScoreRangeRule(ValidationRule):
    """Validate test score ranges are realistic."""

    def __init__(self):
        super().__init__("TEST_SCORE_RANGE", "Test scores must be within valid ranges", "error")

    def validate(self, requirement_set: Dict) -> List[Dict]:
        issues = []
        tests = requirement_set.get("tests", {})

        # TOEFL validation (0-120)
        toefl_min = tests.get("toefl_min")
        if toefl_min is not None:
            if not (0 <= toefl_min <= 120):
                issues.append(
                    {
                        "rule_id": self.rule_id,
                        "severity": self.severity,
                        "message": f"TOEFL minimum score {toefl_min} is outside valid range (0-120)",
                        "field": "tests.toefl_min",
                        "value": toefl_min,
                    }
                )

        # IELTS validation (0-9)
        ielts_min = tests.get("ielts_min")
        if ielts_min is not None:
            if not (0 <= ielts_min <= 9):
                issues.append(
                    {
                        "rule_id": self.rule_id,
                        "severity": self.severity,
                        "message": f"IELTS minimum score {ielts_min} is outside valid range (0-9)",
                        "field": "tests.ielts_min",
                        "value": ielts_min,
                    }
                )

        # GMAT validation (200-800)
        gmat_min = tests.get("gmat_min")
        if gmat_min is not None:
            if not (200 <= gmat_min <= 800):
                issues.append(
                    {
                        "rule_id": self.rule_id,
                        "severity": self.severity,
                        "message": f"GMAT minimum score {gmat_min} is outside valid range (200-800)",
                        "field": "tests.gmat_min",
                        "value": gmat_min,
                    }
                )

        return issues


class ApplicationFeeRangeRule(ValidationRule):
    """Validate application fee ranges."""

    def __init__(self):
        super().__init__(
            "APPLICATION_FEE_RANGE",
            f"Application fees must be between ${FEE_MIN} and ${FEE_MAX}",
            "warning",
        )

    def validate(self, requirement_set: Dict) -> List[Dict]:
        issues = []
        components = requirement_set.get("components", {})

        fee_amount = components.get("fee_amount")
        if fee_amount is not None:
            if not (FEE_MIN <= fee_amount <= FEE_MAX):
                issues.append(
                    {
                        "rule_id": self.rule_id,
                        "severity": self.severity,
                        "message": f"Application fee ${fee_amount} is outside typical range (${FEE_MIN}-${FEE_MAX})",
                        "field": "components.fee_amount",
                        "value": fee_amount,
                    }
                )

        return issues


class DeadlineDateRule(ValidationRule):
    """Validate deadline dates are reasonable."""

    def __init__(self):
        super().__init__(
            "DEADLINE_DATE_VALIDATION", "Deadline dates must be valid and reasonable", "error"
        )

    def validate(self, requirement_set: Dict) -> List[Dict]:
        issues = []
        deadlines = requirement_set.get("deadlines", [])

        for i, deadline in enumerate(deadlines):
            iso_date = deadline.get("iso_date")
            if not iso_date:
                continue

            try:
                deadline_date = date.fromisoformat(iso_date)
                current_date = date.today()

                # Check if date is too far in the past
                if deadline_date < date(current_date.year - 1, 1, 1):
                    issues.append(
                        {
                            "rule_id": self.rule_id,
                            "severity": "warning",
                            "message": f"Deadline date {iso_date} appears to be from a previous year",
                            "field": f"deadlines[{i}].iso_date",
                            "value": iso_date,
                        }
                    )

                # Check if date is too far in the future
                elif deadline_date > date(current_date.year + MAX_FUTURE_YEARS, 12, 31):
                    issues.append(
                        {
                            "rule_id": self.rule_id,
                            "severity": "warning",
                            "message": f"Deadline date {iso_date} is too far in the future",
                            "field": f"deadlines[{i}].iso_date",
                            "value": iso_date,
                        }
                    )

            except ValueError as e:
                issues.append(
                    {
                        "rule_id": self.rule_id,
                        "severity": self.severity,
                        "message": f"Invalid deadline date format: {iso_date} ({e})",
                        "field": f"deadlines[{i}].iso_date",
                        "value": iso_date,
                    }
                )

        return issues


class RequiredFieldsRule(ValidationRule):
    """Validate that essential fields are present."""

    def __init__(self):
        super().__init__(
            "REQUIRED_FIELDS", "Essential program information must be present", "warning"
        )

    def validate(self, requirement_set: Dict) -> List[Dict]:
        issues = []

        # Check program identity
        identity = requirement_set.get("program_identity", {})
        required_identity_fields = ["institution", "program_name"]

        for field in required_identity_fields:
            if not identity.get(field):
                issues.append(
                    {
                        "rule_id": self.rule_id,
                        "severity": self.severity,
                        "message": f"Missing required program identity field: {field}",
                        "field": f"program_identity.{field}",
                        "value": None,
                    }
                )

        # Check that at least some requirements are extracted
        tests = requirement_set.get("tests", {})
        components = requirement_set.get("components", {})
        deadlines = requirement_set.get("deadlines", [])

        has_any_requirement = any(
            [
                tests.get("toefl_min"),
                tests.get("ielts_min"),
                tests.get("gre_status"),
                tests.get("gmat_status"),
                components.get("fee_amount"),
                components.get("letters_count"),
                deadlines,
            ]
        )

        if not has_any_requirement:
            issues.append(
                {
                    "rule_id": self.rule_id,
                    "severity": "error",
                    "message": "No requirements extracted - may indicate extraction failure",
                    "field": "requirements",
                    "value": None,
                }
            )

        return issues


class CitationCompletenessRule(ValidationRule):
    """Validate citation completeness for fail-closed principle."""

    def __init__(self):
        super().__init__(
            "CITATION_COMPLETENESS", "All extracted fields must have proper citations", "error"
        )

    def validate(self, requirement_set: Dict) -> List[Dict]:
        issues = []

        def check_citations(obj, path=""):
            """Recursively check citations for non-empty fields."""
            if isinstance(obj, dict):
                for key, value in obj.items():
                    current_path = f"{path}.{key}" if path else key

                    # Skip citation fields themselves and provenance
                    if key.endswith("_citation") or key == "provenance":
                        continue

                    # If field has a value, check for citation
                    if value is not None and value != "" and value != []:
                        if isinstance(value, (dict, list)):
                            check_citations(value, current_path)
                        else:
                            # Look for corresponding citation field
                            citation_key = f"{key}_citation"
                            parent_dict = obj

                            if citation_key not in parent_dict or not parent_dict[citation_key]:
                                issues.append(
                                    {
                                        "rule_id": self.rule_id,
                                        "severity": self.severity,
                                        "message": f"Field '{current_path}' has value but no citation",
                                        "field": current_path,
                                        "value": value,
                                    }
                                )

            elif isinstance(obj, list):
                for i, item in enumerate(obj):
                    check_citations(item, f"{path}[{i}]")

        # Check main sections
        sections_to_check = ["program_identity", "tests", "components", "deadlines"]
        for section in sections_to_check:
            if section in requirement_set:
                check_citations(requirement_set[section], section)

        return issues


class ConsistencyRule(ValidationRule):
    """Validate internal consistency between fields."""

    def __init__(self):
        super().__init__(
            "INTERNAL_CONSISTENCY", "Fields should be internally consistent", "warning"
        )

    def validate(self, requirement_set: Dict) -> List[Dict]:
        issues = []
        tests = requirement_set.get("tests", {})

        # Check TOEFL min vs preferred
        toefl_min = tests.get("toefl_min")
        toefl_preferred = tests.get("toefl_preferred")

        if toefl_min and toefl_preferred and toefl_preferred < toefl_min:
            issues.append(
                {
                    "rule_id": self.rule_id,
                    "severity": self.severity,
                    "message": f"TOEFL preferred score ({toefl_preferred}) is lower than minimum ({toefl_min})",
                    "field": "tests.toefl_preferred",
                    "value": toefl_preferred,
                }
            )

        # Check IELTS min vs preferred
        ielts_min = tests.get("ielts_min")
        ielts_preferred = tests.get("ielts_preferred")

        if ielts_min and ielts_preferred and ielts_preferred < ielts_min:
            issues.append(
                {
                    "rule_id": self.rule_id,
                    "severity": self.severity,
                    "message": f"IELTS preferred score ({ielts_preferred}) is lower than minimum ({ielts_min})",
                    "field": "tests.ielts_preferred",
                    "value": ielts_preferred,
                }
            )

        # Check GMAT min vs preferred
        gmat_min = tests.get("gmat_min")
        gmat_preferred = tests.get("gmat_preferred")

        if gmat_min and gmat_preferred and gmat_preferred < gmat_min:
            issues.append(
                {
                    "rule_id": self.rule_id,
                    "severity": self.severity,
                    "message": f"GMAT preferred score ({gmat_preferred}) is lower than minimum ({gmat_min})",
                    "field": "tests.gmat_preferred",
                    "value": gmat_preferred,
                }
            )

        return issues


class BusinessRuleValidator:
    """Main validator that applies all business rules."""

    def __init__(self):
        self.rules = [
            TestScoreRangeRule(),
            ApplicationFeeRangeRule(),
            DeadlineDateRule(),
            RequiredFieldsRule(),
            CitationCompletenessRule(),
            ConsistencyRule(),
        ]

    def validate_requirement_set(self, requirement_set: Dict) -> Dict:
        """
        Validate requirement set against all rules.
        Returns validation result with issues categorized by severity.
        """
        all_issues = []

        for rule in self.rules:
            try:
                rule_issues = rule.validate(requirement_set)
                all_issues.extend(rule_issues)
            except Exception as e:
                logger.error(f"Error in validation rule {rule.rule_id}: {e}")
                all_issues.append(
                    {
                        "rule_id": "VALIDATION_ERROR",
                        "severity": "error",
                        "message": f"Validation rule {rule.rule_id} failed: {e}",
                        "field": "validation",
                        "value": None,
                    }
                )

        # Categorize issues by severity
        errors = [issue for issue in all_issues if issue["severity"] == "error"]
        warnings = [issue for issue in all_issues if issue["severity"] == "warning"]
        info = [issue for issue in all_issues if issue["severity"] == "info"]

        # Calculate overall validation result
        is_valid = len(errors) == 0
        confidence_penalty = len(errors) * 0.2 + len(warnings) * 0.1

        original_confidence = requirement_set.get("confidence", 0.5)
        adjusted_confidence = max(0.0, original_confidence - confidence_penalty)

        return {
            "is_valid": is_valid,
            "original_confidence": original_confidence,
            "adjusted_confidence": adjusted_confidence,
            "total_issues": len(all_issues),
            "errors": errors,
            "warnings": warnings,
            "info": info,
            "validation_summary": {
                "rules_applied": len(self.rules),
                "error_count": len(errors),
                "warning_count": len(warnings),
                "info_count": len(info),
            },
        }

    def get_validation_report(self, requirement_sets: List[Dict]) -> Dict:
        """Generate validation report for multiple requirement sets."""
        if not requirement_sets:
            return {"total_sets": 0}

        total_sets = len(requirement_sets)
        valid_sets = 0
        total_errors = 0
        total_warnings = 0
        confidence_distribution = {"high": 0, "medium": 0, "low": 0}

        rule_failure_counts = {}

        for req_set in requirement_sets:
            validation_result = self.validate_requirement_set(req_set)

            if validation_result["is_valid"]:
                valid_sets += 1

            total_errors += len(validation_result["errors"])
            total_warnings += len(validation_result["warnings"])

            # Confidence distribution
            confidence = validation_result["adjusted_confidence"]
            if confidence >= 0.8:
                confidence_distribution["high"] += 1
            elif confidence >= 0.5:
                confidence_distribution["medium"] += 1
            else:
                confidence_distribution["low"] += 1

            # Count rule failures
            for issue in validation_result["errors"] + validation_result["warnings"]:
                rule_id = issue["rule_id"]
                rule_failure_counts[rule_id] = rule_failure_counts.get(rule_id, 0) + 1

        return {
            "total_sets": total_sets,
            "valid_sets": valid_sets,
            "validation_rate": valid_sets / total_sets * 100 if total_sets > 0 else 0,
            "total_errors": total_errors,
            "total_warnings": total_warnings,
            "avg_errors_per_set": total_errors / total_sets if total_sets > 0 else 0,
            "avg_warnings_per_set": total_warnings / total_sets if total_sets > 0 else 0,
            "confidence_distribution": confidence_distribution,
            "most_common_rule_failures": sorted(
                rule_failure_counts.items(), key=lambda x: x[1], reverse=True
            )[:10],
        }
