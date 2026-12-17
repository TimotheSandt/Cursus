"""Niveaux séparés : chaque cours est découpé en niveaux complets (résumé, modules, examen)

Revision ID: b7d41c2e9a10
Revises: 72c0245e9348
Create Date: 2026-12-17 07:30:00

Les cours existants sont convertis : leurs modules sont regroupés par niveau (dans l'ordre),
chaque groupe devient un niveau avec un résumé express (à générer) et un examen de niveau.
L'ancien examen final du cours devient l'examen du dernier niveau (son contenu est gardé).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b7d41c2e9a10'
down_revision: Union[str, Sequence[str], None] = '72c0245e9348'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

LABELS = {
    "debutant": "Débutant",
    "intermediaire": "Intermédiaire",
    "avance": "Avancé",
    "expert": "Expert",
}

courses = sa.table(
    "courses", sa.column("id", sa.Integer), sa.column("level", sa.String)
)
levels = sa.table(
    "course_levels",
    sa.column("id", sa.Integer),
    sa.column("course_id", sa.Integer),
    sa.column("position", sa.Integer),
    sa.column("level", sa.String),
    sa.column("title", sa.String),
    sa.column("description", sa.Text),
    sa.column("notions", sa.JSON),
    sa.column("status", sa.String),
)
modules = sa.table(
    "modules",
    sa.column("id", sa.Integer),
    sa.column("course_id", sa.Integer),
    sa.column("position", sa.Integer),
    sa.column("title", sa.String),
    sa.column("objectives", sa.JSON),
    sa.column("level", sa.String),
    sa.column("level_id", sa.Integer),
    sa.column("kind", sa.String),
)
lessons = sa.table(
    "lessons",
    sa.column("id", sa.Integer),
    sa.column("module_id", sa.Integer),
    sa.column("position", sa.Integer),
    sa.column("kind", sa.String),
    sa.column("title", sa.String),
    sa.column("summary", sa.Text),
)


def _insert(bind: sa.Connection, table: sa.TableClause, **values: object) -> int:
    result = bind.execute(table.insert().values(**values).returning(table.c.id))
    return int(result.scalar_one())


def _convert(bind: sa.Connection) -> None:
    for course_id, course_level in bind.execute(sa.select(courses.c.id, courses.c.level)).all():
        rows = bind.execute(
            sa.select(modules.c.id, modules.c.level)
            .where(modules.c.course_id == course_id)
            .order_by(modules.c.position)
        ).all()
        if not rows:
            continue
        exam_modules = set(
            bind.execute(
                sa.select(lessons.c.module_id).where(
                    lessons.c.kind == "exam", lessons.c.module_id.in_([r.id for r in rows])
                )
            ).scalars()
        )
        groups: list[tuple[str, list[int]]] = []
        for module_id, level in rows:
            if module_id in exam_modules:
                continue
            level = level or course_level
            if groups and groups[-1][0] == level:
                groups[-1][1].append(module_id)
            else:
                groups.append((level, [module_id]))
        if not groups:
            groups.append((course_level, []))
        for position, (level, ids) in enumerate(groups):
            label = LABELS.get(level, level)
            level_id = _insert(
                bind, levels, course_id=course_id, position=position, level=level,
                title=label, description="", notions=[], status="ready",
            )
            recap_id = _insert(
                bind, modules, course_id=course_id, position=0, title="Résumé express",
                objectives=["Revoir l'essentiel du niveau en quelques minutes"], level=level,
                level_id=level_id, kind="recap",
            )
            _insert(
                bind, lessons, module_id=recap_id, position=0, kind="recap",
                title=f"Résumé express : {label}",
                summary="Fiche de rappel et petit test : réussi, il valide le niveau.",
            )
            for i, module_id in enumerate(ids, 1):
                bind.execute(
                    modules.update().where(modules.c.id == module_id)
                    .values(level_id=level_id, position=i, kind="module", level=level)
                )
            last = position == len(groups) - 1
            if last and exam_modules:
                bind.execute(
                    modules.update().where(modules.c.id.in_(exam_modules))
                    .values(level_id=level_id, position=len(ids) + 1, kind="exam", level=level)
                )
            else:
                exam_id = _insert(
                    bind, modules, course_id=course_id, position=len(ids) + 1,
                    title="Examen du niveau",
                    objectives=["Mobiliser toutes les notions du niveau"], level=level,
                    level_id=level_id, kind="exam",
                )
                _insert(
                    bind, lessons, module_id=exam_id, position=0, kind="exam",
                    title=f"Examen du niveau : {label}",
                    summary="Toutes les notions du niveau.",
                )


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('course_levels',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('course_id', sa.Integer(), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('level', sa.String(length=20), nullable=False),
    sa.Column('title', sa.String(length=300), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('notions', sa.JSON(), nullable=False),
    sa.Column('status', sa.String(length=20), server_default='planning', nullable=False),
    sa.Column('error', sa.Text(), nullable=True),
    sa.ForeignKeyConstraint(['course_id'], ['courses.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_course_levels_course_id'), 'course_levels', ['course_id'], unique=False)
    op.add_column('modules', sa.Column('level_id', sa.Integer(), nullable=True))
    op.add_column('modules', sa.Column('kind', sa.String(length=10), server_default='module', nullable=False))
    op.create_index(op.f('ix_modules_level_id'), 'modules', ['level_id'], unique=False)
    op.create_foreign_key('modules_level_id_fkey', 'modules', 'course_levels', ['level_id'], ['id'], ondelete='CASCADE')
    _convert(op.get_bind())


def downgrade() -> None:
    """Downgrade schema."""
    # Les résumés express n'existent pas dans l'ancien schéma : ils sont retirés. Les examens
    # de niveau restent (le cours a alors plusieurs examens).
    op.execute("DELETE FROM lessons WHERE kind = 'recap'")
    op.execute("DELETE FROM modules WHERE kind = 'recap'")
    op.drop_constraint('modules_level_id_fkey', 'modules', type_='foreignkey')
    op.drop_index(op.f('ix_modules_level_id'), table_name='modules')
    op.drop_column('modules', 'kind')
    op.drop_column('modules', 'level_id')
    op.drop_index(op.f('ix_course_levels_course_id'), table_name='course_levels')
    op.drop_table('course_levels')
