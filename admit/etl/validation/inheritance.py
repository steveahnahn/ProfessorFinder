"""Institution hierarchy validation and inheritance resolution."""

import logging
from typing import Dict, List, Optional, Set

logger = logging.getLogger(__name__)


class InheritanceResolver:
    """Resolves and validates institution hierarchy: Institution → School → Department → Program → Track"""

    def __init__(self):
        # Known institution hierarchies for validation
        self.known_hierarchies = {
            "Stanford University": {
                "Graduate School of Business": {"Business Administration": ["MBA", "MSx", "PhD"]},
                "School of Engineering": {
                    "Computer Science": ["MS", "PhD"],
                    "Electrical Engineering": ["MS", "PhD"],
                },
            },
            "Harvard University": {
                "Harvard Business School": {"Business Administration": ["MBA"]},
                "School of Engineering and Applied Sciences": {"Computer Science": ["MS", "PhD"]},
            },
        }

    def validate_hierarchy(self, requirement_set: Dict) -> List[Dict]:
        """Validate that institution hierarchy makes sense."""
        issues = []
        identity = requirement_set.get("program_identity", {})

        institution = identity.get("institution")
        school = identity.get("school")
        department = identity.get("department")
        program_name = identity.get("program_name")
        degree = identity.get("degree")

        # Check for inconsistencies in known hierarchies
        if institution in self.known_hierarchies:
            institution_data = self.known_hierarchies[institution]

            # Validate school belongs to institution
            if school and school not in institution_data:
                # Check for fuzzy matches
                if not self._fuzzy_match_school(school, institution_data.keys()):
                    issues.append(
                        {
                            "type": "hierarchy_mismatch",
                            "severity": "warning",
                            "message": f"School '{school}' not recognized for {institution}",
                            "field": "program_identity.school",
                            "suggestion": self._suggest_school(school, institution_data.keys()),
                        }
                    )

            # Validate department belongs to school
            if school and department and school in institution_data:
                school_data = institution_data[school]
                if department not in school_data:
                    if not self._fuzzy_match_department(department, school_data.keys()):
                        issues.append(
                            {
                                "type": "hierarchy_mismatch",
                                "severity": "warning",
                                "message": f"Department '{department}' not recognized for {school}",
                                "field": "program_identity.department",
                            }
                        )

        # Validate degree type consistency
        if degree and program_name:
            degree_consistency = self._check_degree_program_consistency(degree, program_name)
            if not degree_consistency["consistent"]:
                issues.append(
                    {
                        "type": "degree_program_mismatch",
                        "severity": "warning",
                        "message": degree_consistency["message"],
                        "field": "program_identity.degree",
                        "suggestion": degree_consistency.get("suggestion"),
                    }
                )

        return issues

    def _fuzzy_match_school(self, school: str, known_schools: List[str]) -> bool:
        """Check if school name fuzzy matches any known schools."""
        school_lower = school.lower()

        for known in known_schools:
            known_lower = known.lower()

            # Exact match
            if school_lower == known_lower:
                return True

            # Partial matches
            key_words = ["business", "engineering", "medicine", "law", "education"]
            for keyword in key_words:
                if keyword in school_lower and keyword in known_lower:
                    return True

        return False

    def _suggest_school(self, school: str, known_schools: List[str]) -> Optional[str]:
        """Suggest best matching school from known schools."""
        school_lower = school.lower()

        # Find best match based on keywords
        best_match = None
        best_score = 0

        for known in known_schools:
            known_lower = known.lower()
            score = 0

            # Count matching words
            school_words = set(school_lower.split())
            known_words = set(known_lower.split())
            common_words = school_words & known_words
            score = len(common_words)

            if score > best_score:
                best_score = score
                best_match = known

        return best_match if best_score > 0 else None

    def _fuzzy_match_department(self, department: str, known_departments: List[str]) -> bool:
        """Check if department name fuzzy matches any known departments."""
        dept_lower = department.lower()

        for known in known_departments:
            known_lower = known.lower()

            # Exact match
            if dept_lower == known_lower:
                return True

            # Common abbreviations and variations
            variations = {
                "computer science": ["cs", "comp sci", "computing"],
                "business administration": ["business", "admin"],
                "electrical engineering": ["ee", "electrical", "elect eng"],
            }

            # Check variations
            for canonical, vars in variations.items():
                if canonical in known_lower:
                    if any(var in dept_lower for var in vars):
                        return True

        return False

    def _check_degree_program_consistency(self, degree: str, program_name: str) -> Dict:
        """Check if degree type is consistent with program name."""
        degree_lower = degree.lower()
        program_lower = program_name.lower()

        # Known degree-program patterns
        patterns = {
            "mba": ["business", "management", "administration"],
            "ms": ["master", "science"],
            "ma": ["master", "arts"],
            "phd": ["doctor", "doctoral", "philosophy"],
            "jd": ["law", "juris", "legal"],
            "md": ["medicine", "medical", "doctor"],
        }

        if degree_lower in patterns:
            expected_keywords = patterns[degree_lower]
            has_expected = any(keyword in program_lower for keyword in expected_keywords)

            if not has_expected:
                return {
                    "consistent": False,
                    "message": f"Degree '{degree}' may not match program '{program_name}'",
                    "suggestion": f"Expected program to contain one of: {', '.join(expected_keywords)}",
                }

        return {"consistent": True}

    def resolve_inheritance(self, requirement_sets: List[Dict]) -> List[Dict]:
        """
        Resolve inheritance in requirement sets.
        Lower levels inherit from higher levels: Track ← Program ← Department ← School ← Institution
        """
        # Group by institution hierarchy
        hierarchy_groups = self._group_by_hierarchy(requirement_sets)

        resolved_sets = []

        for group_key, group_sets in hierarchy_groups.items():
            # Apply inheritance within each group
            resolved_group = self._apply_inheritance_to_group(group_sets)
            resolved_sets.extend(resolved_group)

        return resolved_sets

    def _group_by_hierarchy(self, requirement_sets: List[Dict]) -> Dict[str, List[Dict]]:
        """Group requirement sets by institution hierarchy."""
        groups = {}

        for req_set in requirement_sets:
            identity = req_set.get("program_identity", {})

            # Create hierarchy key
            institution = identity.get("institution", "Unknown")
            school = identity.get("school", "Unknown")
            department = identity.get("department", "Unknown")

            key = f"{institution}|{school}|{department}"

            if key not in groups:
                groups[key] = []
            groups[key].append(req_set)

        return groups

    def _apply_inheritance_to_group(self, group_sets: List[Dict]) -> List[Dict]:
        """Apply inheritance rules within a hierarchy group."""
        if len(group_sets) <= 1:
            return group_sets

        # Create inheritance hierarchy
        # Institution level (most general)
        institution_defaults = self._extract_common_values(group_sets, "institution")

        # School level
        school_groups = self._group_by_field(group_sets, "school")
        school_defaults = {}
        for school, school_sets in school_groups.items():
            school_defaults[school] = self._extract_common_values(school_sets, "school")

        # Department level
        dept_groups = self._group_by_field(group_sets, "department")
        dept_defaults = {}
        for dept, dept_sets in dept_groups.items():
            dept_defaults[dept] = self._extract_common_values(dept_sets, "department")

        # Apply inheritance
        resolved_sets = []
        for req_set in group_sets:
            resolved_set = req_set.copy()
            identity = resolved_set.get("program_identity", {})

            institution = identity.get("institution")
            school = identity.get("school")
            department = identity.get("department")

            # Apply inheritance in order: institution → school → department → program
            self._apply_defaults(resolved_set, institution_defaults)

            if school and school in school_defaults:
                self._apply_defaults(resolved_set, school_defaults[school])

            if department and department in dept_defaults:
                self._apply_defaults(resolved_set, dept_defaults[department])

            resolved_sets.append(resolved_set)

        return resolved_sets

    def _group_by_field(self, requirement_sets: List[Dict], field: str) -> Dict[str, List[Dict]]:
        """Group requirement sets by a specific field."""
        groups = {}

        for req_set in requirement_sets:
            identity = req_set.get("program_identity", {})
            field_value = identity.get(field, "Unknown")

            if field_value not in groups:
                groups[field_value] = []
            groups[field_value].append(req_set)

        return groups

    def _extract_common_values(self, requirement_sets: List[Dict], level: str) -> Dict:
        """Extract commonly shared values at a hierarchy level."""
        if not requirement_sets:
            return {}

        # Fields that can be inherited
        inheritable_fields = {
            "tests": ["code_toefl", "code_gre"],  # Institution codes are usually shared
            "components": ["fee_amount"],  # Application fees often shared at school level
        }

        common_values = {}

        for section, fields in inheritable_fields.items():
            for field in fields:
                values = []
                for req_set in requirement_sets:
                    section_data = req_set.get(section, {})
                    value = section_data.get(field)
                    if value is not None:
                        values.append(value)

                # If most sets have the same value, consider it common
                if values and len(values) >= len(requirement_sets) * 0.7:  # 70% threshold
                    most_common = max(set(values), key=values.count)
                    if values.count(most_common) >= len(values) * 0.7:
                        if section not in common_values:
                            common_values[section] = {}
                        common_values[section][field] = most_common

        return common_values

    def _apply_defaults(self, requirement_set: Dict, defaults: Dict) -> None:
        """Apply default values to requirement set if fields are missing."""
        for section, fields in defaults.items():
            if section not in requirement_set:
                requirement_set[section] = {}

            section_data = requirement_set[section]

            for field, default_value in fields.items():
                # Only apply default if field is empty/missing
                if not section_data.get(field):
                    section_data[field] = default_value

                    # Also add inheritance citation
                    citation_field = f"{field}_citation"
                    if citation_field not in section_data:
                        section_data[citation_field] = "inherited_from_hierarchy"

    def validate_post_inheritance(self, requirement_sets: List[Dict]) -> Dict:
        """Validate requirement sets after inheritance resolution."""
        issues = []

        for i, req_set in enumerate(requirement_sets):
            hierarchy_issues = self.validate_hierarchy(req_set)
            for issue in hierarchy_issues:
                issue["requirement_set_index"] = i
                issues.append(issue)

        # Summary statistics
        total_sets = len(requirement_sets)
        sets_with_issues = len(
            set(
                issue["requirement_set_index"]
                for issue in issues
                if "requirement_set_index" in issue
            )
        )

        return {
            "total_requirement_sets": total_sets,
            "sets_with_hierarchy_issues": sets_with_issues,
            "hierarchy_validation_rate": (total_sets - sets_with_issues) / total_sets * 100
            if total_sets > 0
            else 0,
            "total_hierarchy_issues": len(issues),
            "issues_by_type": self._categorize_issues_by_type(issues),
            "all_issues": issues,
        }

    def _categorize_issues_by_type(self, issues: List[Dict]) -> Dict:
        """Categorize issues by type for summary."""
        categories = {}

        for issue in issues:
            issue_type = issue.get("type", "unknown")
            if issue_type not in categories:
                categories[issue_type] = 0
            categories[issue_type] += 1

        return categories
