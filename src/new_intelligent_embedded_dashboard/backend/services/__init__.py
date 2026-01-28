"""
Services Package

This package contains all service modules for the Intelligent Embedded Dashboard backend.
"""

from .ai_dashboard_generator import generate_dashboard_background
from .design_infusion import (
    extract_design_from_image,
    generate_design_from_prompt,
    analyze_dashboard_layout,
    generate_design_with_analysis,
    refine_design_from_feedback
)
from .dashboard_manager import DashboardManager
from .dashboard_creation import DashboardCreator
from .dashboard_deployment import DashboardDeployer
from .dashboard_deletion import (
    delete_dashboard_from_databricks,
    delete_dashboard_from_unity_catalog,
    delete_dashboard_complete
)
from .query_permission_checker import (
    extract_table_names,
    test_dashboard_queries_for_permissions
)
from .table_inspector import (
    list_tables_from_schema,
    get_table_columns,
    create_dataset_from_table
)
from .metrics_discovery import analyze_dashboard_metrics
from .db_service import (
    # Dashboard State Operations
    get_dashboard_state,
    get_user_dashboards,
    create_dashboard_state,
    update_dashboard_state,
    delete_dashboard_state,
    # User Preference Operations
    get_user_preferences,
    get_or_create_user_preferences,
    update_user_preferences,
    add_recent_dashboard,
    add_recent_table,
    # Conversation Session Operations
    generate_session_id,
    get_conversation_session,
    get_user_sessions,
    get_dashboard_sessions,
    create_conversation_session,
    update_conversation_session,
    confirm_session,
    cancel_session,
    delete_conversation_session,
    # Conversation Message Operations
    get_session_messages,
    add_message,
    add_user_message,
    add_agent_message,
    # Utility Functions
    cleanup_old_sessions,
)

__all__ = [
    # AI Generator
    'generate_dashboard_background',
    
    # Design Infusion
    'extract_design_from_image',
    'generate_design_from_prompt',
    'analyze_dashboard_layout',
    'generate_design_with_analysis',
    'refine_design_from_feedback',
    
    # Dashboard Manager
    'DashboardManager',
    'DashboardCreator',
    'DashboardDeployer',
    
    # Dashboard Deletion
    'delete_dashboard_from_databricks',
    'delete_dashboard_from_unity_catalog',
    'delete_dashboard_complete',
    
    # Query Permission Checker
    'extract_table_names',
    'test_dashboard_queries_for_permissions',
    
    # Table Inspector
    'list_tables_from_schema',
    'get_table_columns',
    'create_dataset_from_table',
    
    # Metrics Discovery
    'analyze_dashboard_metrics',
    
    # Database Service - Dashboard State
    'get_dashboard_state',
    'get_user_dashboards',
    'create_dashboard_state',
    'update_dashboard_state',
    'delete_dashboard_state',
    
    # Database Service - User Preferences
    'get_user_preferences',
    'get_or_create_user_preferences',
    'update_user_preferences',
    'add_recent_dashboard',
    'add_recent_table',
    
    # Database Service - Conversation Sessions
    'generate_session_id',
    'get_conversation_session',
    'get_user_sessions',
    'get_dashboard_sessions',
    'create_conversation_session',
    'update_conversation_session',
    'confirm_session',
    'cancel_session',
    'delete_conversation_session',
    
    # Database Service - Conversation Messages
    'get_session_messages',
    'add_message',
    'add_user_message',
    'add_agent_message',
    
    # Database Service - Utilities
    'cleanup_old_sessions',
]
