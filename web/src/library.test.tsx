import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { CellPicker } from "./components/CellPicker";
import { Intro } from "./components/Intro";
import library from "./generated/library.json";
import schemaJson from "./generated/schema.json";
import { initialForm } from "./study";
import type { LibraryCell, Schema } from "./types";

const schema = schemaJson as unknown as Schema;
const cells = library as Record<string, LibraryCell>;

describe("the library by type (v0.9.0.1)", () => {
  const picker = () =>
    render(
      <CellPicker
        schema={schema}
        cells={cells}
        form={initialForm(schema)}
        update={() => {}}
        checkCell={async () => ({ cell: {}, derived: {}, warnings: [] })}
      />,
    );

  it("groups the cell list into cylindrical, prismatic and pouch cells, then the comparison models", () => {
    picker();
    const select = screen.getByLabelText("Library cell");
    const groups = [...select.querySelectorAll("optgroup")].map((g) => g.getAttribute("label"));
    expect(groups).toEqual(["Cylindrical cells", "Prismatic cells", "Pouch cells", "For comparison only (not for design)"]);
    const prismatic = select.querySelector('optgroup[label="Prismatic cells"]')!;
    expect([...prismatic.querySelectorAll("option")].map((o) => o.getAttribute("value"))).toEqual(["CALB", "LFP280"]);
  });

  it("lists every cell to design with, its type and what its model rests on", async () => {
    picker();
    const summary = screen.getByText(/^The library: \d+ cylindrical, 2 prismatic and 1 pouch cells to design with$/);
    await userEvent.setup().click(summary);
    const table = summary.closest("details")!.querySelector("table")!;
    const row = within(table).getByRole("rowheader", { name: /^TURNIGY/ }).closest("tr")!;
    expect(within(row).getByText("pouch")).toBeTruthy();
    expect(within(row).getByText(/67 held-out checks/)).toBeTruthy();
    expect(within(table).queryByRole("rowheader", { name: /LUMPED/ })).toBeNull();
  });

  it("counts the flat cells among those checked against measured data", () => {
    render(<Intro />);
    expect(screen.getByText(/cylindrical, prismatic and pouch/)).toBeTruthy();
  });
});
