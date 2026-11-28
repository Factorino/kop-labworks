# --- External import contract ------------------------------------------------
#
# Implements Import Linter's allow-list for the backend business layers.
#
# Related files
#   - .importlinter names the contract, its source modules and approved packages.
#
# Recipes
#   `just lint`, `just check`, `just pre-commit`.

"""Enforce an allow-list of external imports with Import Linter.

The built-in `forbidden` contract takes a deny-list, which has to grow with
every dependency the project adds and silently lets through anything nobody
thought to list. This contract inverts it: a module may import the standard
library and the external packages named in the contract, and nothing else.

Imports of the project's own modules are not checked here; the `layers`
contract in .importlinter orders those.

Registered in .importlinter under `contract_types`. Import Linter puts the
working directory on sys.path, which is what makes `scripts.import_contracts`
importable when `lint-imports` runs from the repository root.
"""

import sys
from typing import TYPE_CHECKING, cast, override

import grimp
from importlinter import Contract, ContractCheck, fields, output
from importlinter.domain.contract import InvalidContractOptions


if TYPE_CHECKING:
    from importlinter.domain.imports import Module


# --- Contract ----------------------------------------------------------------


class AllowedExternalImportsContract(Contract):
    """Source modules import only the standard library and the allowed packages.

    The source_modules field selects packages and their descendants.
    The allowed_modules field adds packages to Python's standard library.
    The optional_sources field allows a layer to be absent during migration.
    """

    type_name = "allowed_external_imports"

    source_modules = fields.ListField(subfield=fields.ModuleField())
    allowed_modules = fields.ListField(subfield=fields.StringField(), required=False, default=[])
    optional_sources = fields.BooleanField(default=False)

    @override
    def check(self, graph: grimp.ImportGraph, verbose: bool) -> ContractCheck:
        """Collect every import of an external package that is not allowed.

        With `include_external_packages`, grimp represents the standard library
        and third-party packages alike as squashed top-level modules, so
        "squashed" is what tells an external import from one of our own.
        """
        allowed = set(sys.stdlib_module_names) | set(cast("list[str]", self.allowed_modules))
        optional_sources = cast("bool", self.optional_sources)
        violations: list[grimp.DetailedImport] = []

        for source in cast("list[Module]", self.source_modules):
            if source.name not in graph.modules:
                if optional_sources:
                    continue
                msg = f"Module {source.name!r} is missing from the import graph."
                raise InvalidContractOptions({"source_modules": msg})
            violations.extend(_find_violations(graph, source.name, allowed))

        return ContractCheck(kept=not violations, metadata={"violations": violations})

    @override
    def render_broken_contract(self, check: ContractCheck) -> None:
        """Print each disallowed import with its location."""
        for violation in check.metadata["violations"]:
            importer, imported = violation["importer"], violation["imported"]
            output.print_error(f"{importer} is not allowed to import {imported}:")
            output.new_line()
            output.indent_cursor()
            output.print_error(
                f"{importer}:{violation['line_number']}: {violation['line_contents']}",
                bold=False,
            )
            output.new_line()


# --- Import traversal --------------------------------------------------------


def _find_violations(
    graph: grimp.ImportGraph,
    source: str,
    allowed: set[str],
) -> list[grimp.DetailedImport]:
    violations: list[grimp.DetailedImport] = []
    for importer in sorted({source} | graph.find_descendants(source)):
        imports = graph.find_modules_directly_imported_by(importer)
        for imported in sorted(imports - allowed):
            if graph.is_module_squashed(imported):
                violations.extend(graph.get_import_details(importer=importer, imported=imported))
    return violations
