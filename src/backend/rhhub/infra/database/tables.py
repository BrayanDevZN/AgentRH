"""Tabelas criadas na subida (idempotente: IF NOT EXISTS), na ordem das chaves estrangeiras.

Colunas que vieram depois da primeira versão (`NEW_COLUMNS`) são adicionadas com ALTER TABLE se faltarem num banco já
criado.
"""

from __future__ import annotations

import logging

from rhhub.infra.database.executor import SqlExecutor

log = logging.getLogger(__name__)


class Dialect:
    def __init__(self, postgres: bool):
        self.pg = postgres

    def id(self):
        return "BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY" if self.pg else "INTEGER PRIMARY KEY AUTOINCREMENT"

    def bigint(self):
        return "BIGINT" if self.pg else "INTEGER"

    def integer(self):
        return "INTEGER"

    def varchar(self, size: int):
        return f"VARCHAR({size})" if self.pg else "TEXT"

    def text(self):
        return "TEXT"

    def uuid(self):
        return "UUID" if self.pg else "TEXT"

    def bool_false(self):
        return "BOOLEAN NOT NULL DEFAULT FALSE" if self.pg else "INTEGER NOT NULL DEFAULT 0"

    def timestamp_now(self):
        return "TIMESTAMPTZ NOT NULL DEFAULT now()" if self.pg \
            else "TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))"

    def timestamp_nullable(self):
        return "TIMESTAMPTZ" if self.pg else "TEXT"

    def blob(self):
        return "BYTEA" if self.pg else "BLOB"


def statements(d: Dialect) -> list[tuple[str, list[str]]]:
    """(tabela, comandos) na ordem de criação."""
    return [
        ("users", [f"""
            CREATE TABLE IF NOT EXISTS users (
                id          {d.id()},
                public_id   {d.uuid()} NOT NULL,
                name        {d.varchar(120)} NOT NULL,
                email       {d.varchar(255)} NOT NULL,
                cpf         {d.varchar(11)},
                age         {d.integer()},
                gender      {d.varchar(10)},
                password    {d.varchar(100)},
                two_factor  {d.bool_false()},
                role        {d.varchar(10)} NOT NULL DEFAULT 'user',
                provider    {d.varchar(10)} NOT NULL DEFAULT 'local',
                google_sub  {d.varchar(64)},
                created_at  {d.timestamp_now()},
                CONSTRAINT uq_users_public_id UNIQUE (public_id),
                CONSTRAINT uq_users_email UNIQUE (email),
                CONSTRAINT uq_users_cpf UNIQUE (cpf),
                CONSTRAINT uq_users_google_sub UNIQUE (google_sub),
                CONSTRAINT ck_users_role CHECK (role IN ('user', 'admin')),
                CONSTRAINT ck_users_provider CHECK (provider IN ('local', 'google')),
                CONSTRAINT ck_users_gender CHECK (gender IS NULL OR gender IN ('male', 'female', 'other')),
                CONSTRAINT ck_users_local_has_password CHECK (provider <> 'local' OR password IS NOT NULL)
            )"""]),
        ("user_photos", [f"""
            CREATE TABLE IF NOT EXISTS user_photos (
                user_id      {d.bigint()} PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE,
                content      {d.blob()} NOT NULL,
                content_type {d.varchar(20)} NOT NULL,
                updated_at   {d.timestamp_now()},
                CONSTRAINT ck_user_photos_type CHECK (content_type IN ('image/jpeg', 'image/png', 'image/webp'))
            )"""]),
        ("companies", [f"""
            CREATE TABLE IF NOT EXISTS companies (
                id          {d.id()},
                name        {d.varchar(120)} NOT NULL,
                cnpj        {d.varchar(14)} NOT NULL,
                niche       {d.varchar(80)} NOT NULL,
                description {d.text()},
                website     {d.varchar(255)},
                location    {d.varchar(120)},
                instagram   {d.varchar(30)},
                created_by  {d.bigint()} REFERENCES users (id) ON DELETE SET NULL,
                created_at  {d.timestamp_now()},
                CONSTRAINT uq_companies_name UNIQUE (name),
                CONSTRAINT uq_companies_cnpj UNIQUE (cnpj)
            )"""]),
        ("company_photos", [f"""
            CREATE TABLE IF NOT EXISTS company_photos (
                company_id   {d.bigint()} PRIMARY KEY REFERENCES companies (id) ON DELETE CASCADE,
                content_type {d.varchar(20)} NOT NULL,
                content      {d.blob()} NOT NULL,
                updated_at   {d.timestamp_now()},
                CONSTRAINT ck_company_photos_type CHECK (content_type IN ('image/jpeg', 'image/png', 'image/webp'))
            )"""]),
        ("company_members", [f"""
            CREATE TABLE IF NOT EXISTS company_members (
                id          {d.id()},
                company_id  {d.bigint()} NOT NULL REFERENCES companies (id) ON DELETE CASCADE,
                user_id     {d.bigint()} NOT NULL REFERENCES users (id) ON DELETE CASCADE,
                owner       {d.bool_false()},
                permissions {d.varchar(100)} NOT NULL DEFAULT '',
                created_at  {d.timestamp_now()},
                CONSTRAINT uq_company_members UNIQUE (company_id, user_id)
            )"""]),
        ("company_invitations", [f"""
            CREATE TABLE IF NOT EXISTS company_invitations (
                id          {d.id()},
                company_id  {d.bigint()} NOT NULL REFERENCES companies (id) ON DELETE CASCADE,
                email       {d.varchar(255)} NOT NULL,
                permissions {d.varchar(100)} NOT NULL DEFAULT '',
                invited_by  {d.bigint()} REFERENCES users (id) ON DELETE SET NULL,
                created_at  {d.timestamp_now()},
                CONSTRAINT uq_company_invitations UNIQUE (company_id, email)
            )"""]),
        ("vacancies", [f"""
            CREATE TABLE IF NOT EXISTS vacancies (
                id          {d.id()},
                created_by  {d.bigint()} REFERENCES users (id) ON DELETE SET NULL,
                company_id  {d.bigint()} REFERENCES companies (id) ON DELETE CASCADE,
                name        {d.varchar(160)} NOT NULL,
                description {d.text()} NOT NULL,
                requirements {d.text()},
                responsibilities {d.text()},
                stages      {d.text()},
                expires_at  {d.timestamp_nullable()},
                created_at  {d.timestamp_now()}
            )"""]),
        # depois da coluna company_id (que bancos antigos ganham por ALTER); o nome é único dentro da empresa
        ("vacancies_index", ["CREATE UNIQUE INDEX IF NOT EXISTS uq_vacancies_company_name "
                             "ON vacancies (COALESCE(company_id, 0), name)"]),
        ("vacancy_photos", [f"""
            CREATE TABLE IF NOT EXISTS vacancy_photos (
                vacancy_id   {d.bigint()} PRIMARY KEY REFERENCES vacancies (id) ON DELETE CASCADE,
                content      {d.blob()} NOT NULL,
                content_type {d.varchar(20)} NOT NULL,
                updated_at   {d.timestamp_now()},
                CONSTRAINT ck_vacancy_photos_type CHECK (content_type IN ('image/jpeg', 'image/png', 'image/webp'))
            )"""]),
        ("resumes", [f"""
            CREATE TABLE IF NOT EXISTS resumes (
                id           {d.id()},
                user_id      {d.bigint()} NOT NULL REFERENCES users (id) ON DELETE CASCADE,
                vacancy_id   {d.bigint()} NOT NULL REFERENCES vacancies (id) ON DELETE CASCADE,
                file         {d.blob()} NOT NULL,
                file_name    {d.varchar(255)} NOT NULL,
                content_type {d.varchar(120)} NOT NULL,
                status       {d.varchar(10)} NOT NULL DEFAULT 'pending',
                reason       {d.text()},
                stage        {d.varchar(60)} NOT NULL DEFAULT 'Triagem',
                created_at   {d.timestamp_now()},
                CONSTRAINT uq_resumes_user_vacancy UNIQUE (user_id, vacancy_id),
                CONSTRAINT ck_resumes_status CHECK (status IN ('pending', 'aproved', 'recuse'))
            )""",
            "CREATE INDEX IF NOT EXISTS idx_resumes_vacancy ON resumes (vacancy_id)",
            "CREATE INDEX IF NOT EXISTS idx_resumes_status ON resumes (status)"]),
        ("saved_resumes", [f"""
            CREATE TABLE IF NOT EXISTS saved_resumes (
                id           {d.id()},
                user_id      {d.bigint()} NOT NULL REFERENCES users (id) ON DELETE CASCADE,
                title        {d.varchar(80)} NOT NULL,
                file         {d.blob()} NOT NULL,
                file_name    {d.varchar(255)} NOT NULL,
                content_type {d.varchar(120)} NOT NULL,
                created_at   {d.timestamp_now()},
                CONSTRAINT uq_saved_resumes_user_title UNIQUE (user_id, title)
            )""",
            "CREATE INDEX IF NOT EXISTS idx_saved_resumes_user ON saved_resumes (user_id)"]),
        ("vacancy_invitations", [f"""
            CREATE TABLE IF NOT EXISTS vacancy_invitations (
                id              {d.id()},
                vacancy_id      {d.bigint()} NOT NULL REFERENCES vacancies (id) ON DELETE CASCADE,
                user_id         {d.bigint()} NOT NULL REFERENCES users (id) ON DELETE CASCADE,
                saved_resume_id {d.bigint()} REFERENCES saved_resumes (id) ON DELETE SET NULL,
                invited_by      {d.bigint()} REFERENCES users (id) ON DELETE SET NULL,
                status          {d.varchar(10)} NOT NULL DEFAULT 'pending',
                created_at      {d.timestamp_now()},
                responded_at    {d.timestamp_nullable()},
                CONSTRAINT uq_vacancy_invitations UNIQUE (vacancy_id, user_id),
                CONSTRAINT ck_vacancy_invitations_status CHECK (status IN ('pending', 'accepted', 'declined'))
            )""",
            "CREATE INDEX IF NOT EXISTS idx_vacancy_invitations_user ON vacancy_invitations (user_id)"]),
        ("dead_letters", [f"""
            CREATE TABLE IF NOT EXISTS dead_letters (
                id              {d.id()},
                topic           {d.varchar(120)} NOT NULL,
                message_key     {d.varchar(255)},
                kafka_partition {d.integer()},
                kafka_offset    {d.bigint()},
                payload         {d.text()} NOT NULL,
                error_type      {d.varchar(255)} NOT NULL,
                error_message   {d.text()},
                attempts        {d.integer()} NOT NULL DEFAULT 1,
                status          {d.varchar(10)} NOT NULL DEFAULT 'failed',
                created_at      {d.timestamp_now()},
                resolved_at     {d.timestamp_nullable()},
                CONSTRAINT uq_dead_letters_origin UNIQUE (topic, kafka_partition, kafka_offset),
                CONSTRAINT ck_dead_letters_status CHECK (status IN ('failed', 'resolved'))
            )""",
            "CREATE INDEX IF NOT EXISTS idx_dead_letters_key ON dead_letters (topic, message_key)",
            "CREATE INDEX IF NOT EXISTS idx_dead_letters_status ON dead_letters (status)"]),
        ("notifications", [f"""
            CREATE TABLE IF NOT EXISTS notifications (
                id         {d.id()},
                user_id    {d.bigint()} NOT NULL REFERENCES users (id) ON DELETE CASCADE,
                title      {d.varchar(160)} NOT NULL,
                message    {d.text()} NOT NULL,
                link       {d.varchar(255)},
                is_read    {d.bool_false()},
                created_at {d.timestamp_now()}
            )""",
            "CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications (user_id, created_at)"]),
    ]


def new_columns(d: Dialect) -> dict[str, list[tuple[str, str]]]:
    """Colunas que bancos já criados talvez não tenham (também constam no CREATE TABLE)."""
    return {
        "vacancies": [("company_id", d.bigint() + " REFERENCES companies (id) ON DELETE CASCADE"),
                      ("requirements", d.text()), ("responsibilities", d.text()), ("stages", d.text()),
                      ("expires_at", d.timestamp_nullable())],
        "companies": [("instagram", d.varchar(30))],
        "resumes": [("stage", d.varchar(60) + " NOT NULL DEFAULT 'Triagem'")],
    }


async def create_tables(sql: SqlExecutor) -> None:
    d = Dialect(sql.postgres)
    additions = new_columns(d)
    names = []
    for table, commands in statements(d):
        for command in commands:
            await sql.update(command)
        for column, definition in additions.get(table, []):
            if sql.postgres:
                check = ("SELECT 1 AS found FROM information_schema.columns WHERE table_schema = current_schema() "
                         "AND table_name = :table AND column_name = :column")
            else:
                check = "SELECT 1 AS found FROM pragma_table_info(:table) WHERE name = :column"
            if not await sql.query(check, {"table": table, "column": column}):
                log.info("Migração: adicionando a coluna %s.%s", table, column)
                await sql.update(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
        names.append(table)
    log.info("Tabelas prontas: %s", names)
