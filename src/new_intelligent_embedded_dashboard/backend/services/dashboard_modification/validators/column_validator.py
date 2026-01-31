"""
Column Validator

Validates column references in widget configurations and provides suggestions for typos.
"""

from typing import List, Dict, Any, Optional, Set
from dataclasses import dataclass
from difflib import SequenceMatcher


@dataclass
class ValidationResult:
    """Result of a validation check."""
    is_valid: bool
    error: Optional[str] = None
    suggestions: Optional[List[str]] = None


class ColumnValidator:
    """
    Validator for column references in widget configurations.
    
    Provides:
    - Column existence validation
    - Similarity-based suggestions for typos
    - Widget config validation
    """
    
    # Column field names that should be validated
    COLUMN_FIELDS = [
        "value_column",
        "x_column",
        "y_column",
        "category_column",
        "color_column",
        "column",
        "filter_column",
    ]
    
    # List column fields (columns is a list of column names)
    LIST_COLUMN_FIELDS = [
        "columns",
        "row_columns",
        "column_columns",
    ]
    
    def __init__(self, available_columns: List[Dict[str, Any]]):
        """
        Initialize validator with available columns.
        
        Args:
            available_columns: List of column info dicts with 'name' key
        """
        self.columns = {col["name"]: col for col in available_columns}
        self.column_names: Set[str] = set(self.columns.keys())
    
    def validate_column(self, column_name: str) -> ValidationResult:
        """
        Validate a single column reference.
        
        Args:
            column_name: The column name to validate
            
        Returns:
            ValidationResult with is_valid, error, and suggestions
        """
        if column_name in self.column_names:
            return ValidationResult(is_valid=True)
        
        # Column not found - find similar names for suggestions
        suggestions = self._find_similar(column_name)
        
        return ValidationResult(
            is_valid=False,
            error=f"Column '{column_name}' does not exist",
            suggestions=suggestions if suggestions else list(self.column_names)[:5],
        )
    
    def validate_config(self, config: Dict[str, Any]) -> ValidationResult:
        """
        Validate all column references in a widget configuration.
        
        Args:
            config: Widget configuration dictionary
            
        Returns:
            ValidationResult - valid if all columns exist, otherwise first error
        """
        errors = []
        all_suggestions = []
        
        # Check single-column fields
        for field in self.COLUMN_FIELDS:
            if field in config and config[field]:
                column_name = config[field]
                result = self.validate_column(column_name)
                if not result.is_valid:
                    errors.append(f"{field}: {result.error}")
                    if result.suggestions:
                        all_suggestions.extend(result.suggestions)
        
        # Check list-column fields
        for field in self.LIST_COLUMN_FIELDS:
            if field in config and config[field]:
                column_list = config[field]
                if isinstance(column_list, list):
                    for column_name in column_list:
                        result = self.validate_column(column_name)
                        if not result.is_valid:
                            errors.append(f"{field}: {result.error}")
                            if result.suggestions:
                                all_suggestions.extend(result.suggestions)
        
        if errors:
            return ValidationResult(
                is_valid=False,
                error="; ".join(errors),
                suggestions=list(set(all_suggestions))[:5],
            )
        
        return ValidationResult(is_valid=True)
    
    def _find_similar(self, column_name: str, threshold: float = 0.6) -> List[str]:
        """
        Find similar column names using sequence matching.
        
        Args:
            column_name: The (possibly misspelled) column name
            threshold: Minimum similarity ratio (0.0 to 1.0)
            
        Returns:
            List of similar column names, sorted by similarity
        """
        similarities = []
        column_lower = column_name.lower()
        
        for name in self.column_names:
            # Calculate similarity ratio
            ratio = SequenceMatcher(None, column_lower, name.lower()).ratio()
            
            # Also check if the search term is contained in the column name
            if column_lower in name.lower() or name.lower() in column_lower:
                ratio = max(ratio, 0.7)  # Boost partial matches
            
            if ratio >= threshold:
                similarities.append((name, ratio))
        
        # Sort by similarity (highest first) and return names only
        similarities.sort(key=lambda x: x[1], reverse=True)
        return [name for name, _ in similarities[:5]]
    
    def get_column_info(self, column_name: str) -> Optional[Dict[str, Any]]:
        """Get information about a specific column."""
        return self.columns.get(column_name)
    
    def get_measure_columns(self) -> List[str]:
        """Get list of measure column names."""
        return [name for name, info in self.columns.items() if info.get("is_measure", False)]
    
    def get_dimension_columns(self) -> List[str]:
        """Get list of dimension column names."""
        return [name for name, info in self.columns.items() if not info.get("is_measure", False)]
    
    def get_timestamp_columns(self) -> List[str]:
        """Get list of timestamp/date column names."""
        timestamp_types = {"timestamp", "date", "datetime"}
        return [
            name for name, info in self.columns.items()
            if any(t in info.get("type", "").lower() for t in timestamp_types)
        ]
    
    def suggest_aggregation(self, column_name: str) -> str:
        """
        Suggest appropriate aggregation for a column.
        
        Args:
            column_name: The column name
            
        Returns:
            Suggested aggregation type
        """
        col_info = self.columns.get(column_name)
        if not col_info:
            return "COUNT"  # Default for unknown columns
        
        if col_info.get("is_measure", False):
            return "NONE"  # Measures are pre-aggregated
        
        col_type = col_info.get("type", "").upper()
        
        # Numeric types can use SUM, AVG, etc.
        if any(t in col_type for t in ["INT", "BIGINT", "DOUBLE", "DECIMAL", "FLOAT"]):
            return "SUM"
        
        # String/categorical types should use COUNT
        return "COUNT"
