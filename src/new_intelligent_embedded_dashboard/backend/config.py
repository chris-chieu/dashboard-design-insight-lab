from importlib import resources
from typing import ClassVar, Optional
from pydantic_settings import BaseSettings, SettingsConfigDict
from pathlib import Path
from pydantic import Field, AliasChoices
from dotenv import load_dotenv
from .._metadata import app_name, app_slug, api_prefix

# project root is the parent of the src folder
project_root = Path(__file__).parent.parent.parent.parent
env_file = project_root / ".env"

if env_file.exists():
    load_dotenv(dotenv_path=env_file)


class DatabaseConfig(BaseSettings):
    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        extra="ignore",
    )
    port: int = Field(
        description="The port of the database", default=5432, validation_alias="PGPORT"
    )
    database_name: str = Field(
        description="The name of the database", default="databricks_postgres"
    )
    instance_name: str = Field(
        description="The Lakebase instance name. Prefer an explicit DATABRICKS_DATABASE_INSTANCE_NAME; "
        "fall back to PGAPPNAME (which Databricks sets to the app name, only correct when app name == instance name).",
        validation_alias=AliasChoices("DATABRICKS_DATABASE_INSTANCE_NAME", "PGAPPNAME"),
    )


class DatabricksConfig(BaseSettings):
    """Configuration for Databricks services integration"""
    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        extra="ignore",
    )
    
    # SQL Warehouse ID for executing queries
    warehouse_id: str = Field(
        description="Databricks SQL Warehouse ID for query execution (injected from the bound sql_warehouse app resource)",
        validation_alias="DATABRICKS_WAREHOUSE_ID",
        default="",
    )
    
    # Default Unity Catalog and Schema
    default_catalog: str = Field(
        description="Default Unity Catalog name",
        validation_alias="DATABRICKS_CATALOG",
        default="main",
    )
    default_schema: str = Field(
        description="Default Schema name",
        validation_alias="DATABRICKS_SCHEMA",
        default="default",
    )
    
    # LLM Configuration
    llm_model: str = Field(
        description="LLM model for text generation (e.g., databricks-claude-sonnet-4)",
        validation_alias="DATABRICKS_LLM_MODEL",
        default="databricks-claude-sonnet-4",
    )
    vision_model: str = Field(
        description="Vision model for image analysis (e.g., databricks-claude-sonnet-4)",
        validation_alias="DATABRICKS_VISION_MODEL",
        default="databricks-claude-sonnet-4",
    )
    
    # Dashboard parent path
    dashboard_parent_path: str = Field(
        description="Parent path for created dashboards",
        validation_alias="DATABRICKS_DASHBOARD_PATH",
        default="/Shared",
    )


class AppConfig(BaseSettings):
    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        env_file=env_file,
        env_prefix=f"{app_slug.upper()}_",
        extra="ignore",
        env_nested_delimiter="__",
    )
    app_name: str = Field(default=app_name)
    api_prefix: str = Field(default=api_prefix)
    db: DatabaseConfig = DatabaseConfig()  # pyright: ignore[reportCallIssue]
    databricks: DatabricksConfig = DatabricksConfig()  # pyright: ignore[reportCallIssue]

    @property
    def static_assets_path(self) -> Path:
        return Path(str(resources.files(app_slug))).joinpath("__dist__")


conf = AppConfig()
