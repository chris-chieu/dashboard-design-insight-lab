import os
from functools import cached_property
from databricks.sdk.errors import NotFound
from sqlalchemy import Engine
from openai import OpenAI
from .config import conf, AppConfig
from databricks.sdk import WorkspaceClient
from sqlmodel import SQLModel, Session, text
from sqlalchemy import create_engine, event
from .logger import logger

# Import db_tables to register them with SQLModel.metadata
# This ensures create_all() will create these tables
from .db_tables import (  # noqa: F401
    DashboardStateTable,
    UserPreferenceTable,
    ConversationSessionTable,
    ConversationMessageTable,
    DB_SCHEMA,
)


class Runtime:
    def __init__(self) -> None:
        self.config: AppConfig = conf

    @cached_property
    def ws_sp(self) -> WorkspaceClient:
        """
        Service Principal WorkspaceClient for database/admin operations.
        
        Uses OAuth M2M (client_id/client_secret from environment).
        This is required for Lakebase database connections.
        """
        logger.info("Creating Service Principal WorkspaceClient for database operations")
        return WorkspaceClient(
            auth_type="oauth-m2m",
            # Don't use PAT for SP client
            token=None,
        )

    @cached_property
    def ws(self) -> WorkspaceClient:
        """
        PAT-based WorkspaceClient for Lakeview/dashboard operations.
        
        Uses DATABRICKS_TOKEN from environment for dashboard API calls.
        Matches the old intelligent-embedded-dashboard approach - just token, nothing else.
        Falls back to service principal if no PAT is available.
        """
        pat_token = os.environ.get("DATABRICKS_TOKEN")
        
        if pat_token:
            logger.info("Creating PAT WorkspaceClient for dashboard operations")
            # Use auth_type="pat" to force PAT-only authentication
            # This prevents SDK from detecting OAuth env vars
            return WorkspaceClient(
                auth_type="pat",
                token=pat_token,
                client_id=None,
                client_secret=None,
            )
        
        # Fallback: use service principal client
        logger.info("No PAT token found, using SP client for dashboard operations")
        return self.ws_sp

    @cached_property
    def llm_client(self) -> OpenAI:
        """
        OpenAI-compatible client for Databricks foundation models.
        
        Uses the workspace URL as base_url and PAT/OAuth token for auth.
        This allows calling models like databricks-claude-sonnet-4.
        """
        workspace_url = self.ws.config.host
        token = os.environ.get("DATABRICKS_TOKEN")

        if not token:
            # No PAT: derive a bearer token from the service-principal OAuth client.
            try:
                token = self.ws_sp.config.oauth_token().access_token
            except Exception:
                token = None

        if not token:
            # Robust fallback: pull the bearer token out of the authenticated headers.
            try:
                headers = self.ws_sp.config.authenticate() or {}
                auth = headers.get("Authorization", "")
                if auth.startswith("Bearer "):
                    token = auth.split(" ", 1)[1]
            except Exception:
                token = None

        if not token:
            raise ValueError("No authentication token available for LLM client")

        logger.info("Creating OpenAI client for Databricks foundation models")
        return OpenAI(
            base_url=f"{workspace_url}/serving-endpoints",
            api_key=token,
        )

    @cached_property
    def engine_url(self) -> str:
        # Use service principal client for database operations
        instance = self.ws_sp.database.get_database_instance(self.config.db.instance_name)
        prefix = "postgresql+psycopg"
        host = instance.read_write_dns
        port = self.config.db.port
        database = self.config.db.database_name
        username = (
            self.ws_sp.config.client_id
            if self.ws_sp.config.client_id
            else self.ws_sp.current_user.me().user_name
        )
        return f"{prefix}://{username}:@{host}:{port}/{database}"

    def _before_connect(self, dialect, conn_rec, cargs, cparams):
        # Use service principal client to generate database credentials
        cred = self.ws_sp.database.generate_database_credential(
            instance_names=[self.config.db.instance_name]
        )
        cparams["password"] = cred.token

    @property
    def engine(self) -> Engine:
        engine = create_engine(
            self.engine_url,
            pool_recycle=45 * 60,
            connect_args={"sslmode": "require"},
            pool_size=4,
        )  # 45 minutes
        event.listens_for(engine, "do_connect")(self._before_connect)
        return engine

    def get_session(self) -> Session:
        return Session(self.engine)

    def validate_db(self) -> None:
        logger.info(
            f"Validating database connection to instance {self.config.db.instance_name}"
        )
        # check if the database instance exists (use service principal client)
        try:
            self.ws_sp.database.get_database_instance(self.config.db.instance_name)
        except NotFound:
            raise ValueError(
                f"Database instance {self.config.db.instance_name} does not exist"
            )

        # check if a connection to the database can be established
        try:
            with self.get_session() as session:
                session.connection().execute(text("SELECT 1"))
                session.close()

        except Exception:
            raise ConnectionError("Failed to connect to the database")

        logger.info(
            f"Database connection to instance {self.config.db.instance_name} validated successfully"
        )

    def initialize_models(self) -> None:
        logger.info("Initializing database models")
        
        # Create schema if it doesn't exist
        with self.get_session() as session:
            logger.info(f"Creating schema '{DB_SCHEMA}' if not exists")
            session.execute(text(f"CREATE SCHEMA IF NOT EXISTS {DB_SCHEMA}"))
            session.commit()
        
        # Create all tables in the schema
        SQLModel.metadata.create_all(self.engine)
        logger.info("Database models initialized successfully")


rt = Runtime()
