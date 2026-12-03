import { ArrowDownUp, ListFilter, Search } from "lucide-react";
import { useId } from "react";

import { Button, Popover } from "@/shared/ui";

import type { FilterGroup, ListOption, useListQuery } from "./use-list-query";

import "./list-controls.css";

export function ListControls({
    label,
    groups,
    sorts,
    state,
    maxLength = 200,
}: {
    label: string;
    groups: readonly FilterGroup[];
    sorts: readonly ListOption[];
    state: ReturnType<typeof useListQuery>;
    maxLength?: number;
}) {
    const name = useId();
    const active = Object.values(state.filters).filter(Boolean).length;
    const currentSort = sorts.find(({ value }) => value === state.sort)?.label;

    return (
        <div className="control-group list-controls">
            <label className="list-search">
                <span className="visually-hidden">{label}</span>
                <Search size={16} aria-hidden />
                <input
                    type="search"
                    value={state.text}
                    placeholder={label}
                    maxLength={maxLength}
                    onChange={(event) => state.setText(event.target.value)}
                />
            </label>
            <div className="list-controls__actions">
                <Popover
                    label={active ? `Фильтры, выбрано ${active}` : "Фильтры"}
                    tooltip="Фильтры"
                    className={`control-group__icon${active ? " control-group__icon--active" : ""}`}
                    trigger={
                        <>
                            <ListFilter size={18} aria-hidden />
                            {active > 0 && (
                                <span className="filter-count" aria-hidden>
                                    {active}
                                </span>
                            )}
                        </>
                    }
                >
                    {() => (
                        <>
                            {groups.map(({ key, label: title, options }) => (
                                <fieldset className="compact-stack filter-options" key={key}>
                                    <legend>{title}</legend>
                                    {[{ value: "", label: "Все" }, ...options].map(
                                        ({ value, label }) => (
                                            <Choice
                                                key={value}
                                                name={`${name}-${key}`}
                                                checked={(state.filters[key] ?? "") === value}
                                                onChange={() => state.setCriterion(key, value)}
                                            >
                                                {label}
                                            </Choice>
                                        ),
                                    )}
                                </fieldset>
                            ))}
                            {active > 0 && (
                                <Button onClick={state.clearFilters}>Сбросить фильтры</Button>
                            )}
                        </>
                    )}
                </Popover>
                <Popover
                    label={currentSort ? `Сортировка, ${currentSort}` : "Сортировка"}
                    tooltip={currentSort ? `Сортировка · ${currentSort}` : "Сортировка"}
                    className={`control-group__icon${state.sort !== sorts[0]?.value ? " control-group__icon--active" : ""}`}
                    trigger={<ArrowDownUp size={18} aria-hidden />}
                >
                    {(close) => (
                        <fieldset className="compact-stack filter-options">
                            <legend>Сортировка</legend>
                            {sorts.map(({ value, label }) => (
                                <Choice
                                    key={value}
                                    name={`${name}-sort`}
                                    checked={state.sort === value}
                                    onChange={() => {
                                        state.setCriterion("sort", value);
                                        close();
                                    }}
                                >
                                    {label}
                                </Choice>
                            ))}
                        </fieldset>
                    )}
                </Popover>
            </div>
        </div>
    );
}

function Choice({
    name,
    checked,
    onChange,
    children,
}: {
    name: string;
    checked: boolean;
    onChange: () => void;
    children: string;
}) {
    return (
        <label className="list-choice">
            <input type="radio" name={name} checked={checked} onChange={onChange} />
            {children}
        </label>
    );
}
