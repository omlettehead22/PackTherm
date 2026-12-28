// A short brief for each section of the site (v0.6.20): one plain sentence anyone can follow, and the
// engineering behind it under "Learn more". Kept here, in one place, so the wording can be read and
// checked together; each brief must stay true to what the section and PackTherm actually do.
export interface Brief {
  line: string;
  more: string[];
}

export const BRIEFS = {
  // -- setting up a study
  examples: {
    line: "Not sure where to start? Pick an example: it fills in every section below, and you can change anything.",
    more: [
      "Most examples use the LG M50, a 21700 cylindrical cell with an NMC 811 cathode: a motorway trip in the heat with a rapid charge, a steady 1.5C discharge, city driving (WLTC), and four questions about phase-change material. The last is a stack of prismatic cells.",
      "A good way to learn what moves the answer: run an example, then change one thing (the ambient temperature, the duty or a limit) and run it again.",
    ],
  },
  study: {
    line: "Give the study a name, and set the temperature of the air around the battery.",
    more: [
      "The ambient temperature is the air around the module, and the air the coolant's radiator rejects heat to. Without a chiller, liquid cooling can't bring the cells below it.",
      "Fast mode uses a coarser grid inside each cell and longer time steps, and runs about five times quicker. In our checks its peak temperatures came within about 0.1 K of normal mode, with the same picks. Explore in fast mode; quote numbers from normal mode.",
    ],
  },
  tests: {
    line: "Add the files from your cell's tests. PackTherm reads them, sorts them, and says what a fit to them would still need.",
    more: [
      "A fit needs a slow full discharge (C/10 or slower), which gives the capacity and the open-circuit voltage, and a pulse test or a lively drive cycle at each temperature, which show the resistance. A full discharge at a working rate shows the losses that build up over minutes.",
      "Design studies need the cell tested at three temperatures or more, because its losses change several-fold from hot to cold.",
      "It reads CSV and MATLAB (.mat, v7 or earlier) files, and finds the time, current, voltage and temperature columns by name. An Excel sheet has to be saved as CSV first.",
    ],
  },
  cell: {
    line: "Choose the battery cell the pack is built from: one from the library, or your own from its datasheet.",
    more: [
      "How hot a cell gets depends on how much heat it makes (set mostly by its internal resistance and the current) and how easily that heat leaves (its size, mass, heat capacity and how well heat moves through it).",
      "Library cells marked as fitted were fitted to measured tests on real cells, and each records the temperatures and currents its tests covered; a study warns when it goes beyond them. For your own cell, give the datasheet values; PackTherm fills in the rest from the chemistry and says what it assumed.",
    ],
  },
  duty: {
    line: "Describe what the battery does: a drive, a charge, a steady discharge, or your own sequence.",
    more: [
      "The duty sets the current through every cell over time, and so the heat. Current is often given as a C-rate: 1C empties a full cell in an hour, 2C in half an hour. Heat from resistance grows with the square of the current, so doubling the C-rate roughly quadruples it.",
      "The road trip and city driving duties are turned into cell current from the pack's size and voltage. After the event, the pack rests, so the study can see how long it takes to cool down again.",
    ],
  },
  limits: {
    line: "Set what a design must stay within to pass: how hot the cells get, how uneven, and how soon they are ready again.",
    more: [
      "The peak temperature limit is the hottest any cell may get; heat speeds up ageing, and datasheets set a maximum. The in-cell spread is the difference between a cell's core and its surface, which grows with fast charging and strong cooling on one face.",
      '"Ready again within" is how long the pack may take to come back near ambient (with any phase-change material frozen again) before the next trip. Cell-to-cell spread and capacity left after years of use are reported, and become limits if you set them.',
    ],
  },
  designs: {
    line: "Choose the cooling options to compare. PackTherm simulates every combination and checks each against your limits.",
    more: [
      "Cooling: none (sealed), forced air past the cells, a cold plate under them, or a ribbon tube wrapped along their sides with coolant inside. Flows are per cell. A chiller can cool the coolant below ambient, at the cost of its electricity.",
      "Flat cells (pouch and prismatic) stand face to face in a stack. They can't take a ribbon; instead, fin plates can sit between them: thin aluminium sheets bonded to the cells' faces that carry heat down to a cold plate. Forced air runs through the gaps between their faces.",
      "Packing sets how cylindrical cells are laid out: hex packs them tighter than square. What fills the gaps between the cells, and how wide they are, is set in the next section.",
    ],
  },
  pcm: {
    line: "Choose what fills the gaps between the cells: air, a foam pad, or a phase-change material (PCM) that melts and soaks up heat.",
    more: [
      "A PCM is a wax that melts over a narrow range of temperatures. While it melts it takes in heat without getting hotter, so a short peak (a fast charge, a hill climb) is flattened. Once it has all melted it stops helping, and it has to freeze again, giving its heat back, before the next peak.",
      "Pick a melting point a few degrees above where the cells sit between peaks, and below your peak limit. Wider gaps hold more PCM (more heat soaked up) but add mass. Plain wax conducts heat poorly; the -EG versions, with expanded graphite, carry heat about 20 times better but store about 14 % less.",
      "Each PCM design is compared in the results with the same cooling without it, so you can see what the PCM adds.",
      "A foam pad (between flat cells, to take up their swelling) stores little heat and conducts poorly: it nearly cuts each cell off from its neighbours.",
    ],
  },
  advanced: {
    line: "Fine-tune the assumptions behind the study. The defaults suit most studies.",
    more: [
      "These cover the cells on the module wall, how much heat leaks through the wall, the margin for a worn cell's higher resistance (each pick is re-checked with it), the chiller's efficiency and when it runs, the mass of the cooling hardware per pack, and the battery-life estimate (NREL's BLAST-Lite ageing models, with the duty once a day).",
    ],
  },
  // -- reading the results
  summary: {
    line: "What was simulated, and how many designs passed your limits.",
    more: [
      'A design passes if every cell stays within the temperature and spread limits and the pack is ready again in time. "On the trade-off front" means no other passing design is both lighter and cheaper to run.',
      "Every number is an estimate from PackTherm's models, with the assumptions listed in the notes and in the results file. The tags say which mode and cell model made them.",
    ],
  },
  picks: {
    line: "Three suggestions from the designs that pass: the lightest, the cheapest to run, and a balance of the two.",
    more: [
      "All three come from the trade-off front. The balanced pick is the front design closest to ideal (lightest and cheapest to run at once), with mass and energy each scaled across the front. Each pick is re-run with a worn cell's higher resistance; one that fails then is flagged.",

      "On a drive with braking (results from 0.11.3) each card gives the braking the pack took back, and its share of the braking the drive offered. Braking the charge map refused (cells too cold or too hot to charge) counts in the running energy, as the fans' energy does: the friction brakes took it, and the car has to make it up.",
      "In a cold study (results from 0.11.1) each card also gives the design's heater, when the cells were warm, the energy spent warming them (and how much of it came from the grid, before the duty or while charging), and how long the charger held back (on a drive with braking, the braking it refused instead: 0.11.2). From 0.11.3 the refused braking counts in the running energy too, so a heater that wins braking back is credited for it.",
    ],
  },
  chart: {
    line: "Each dot is a design: across, the mass it adds; up, the energy its cooling uses. Lower and further left is better.",
    more: [
      "Mass added is the filler and cooling hardware per cell, as a share of the cell's own mass. Energy is what the fans, pumps, chiller and any heater use, with any braking the charge map refused, as a share of the energy the cells move in and out. Designs that fail a limit are drawn hollow, squares have a chiller, and the stepped line is the trade-off front.",
      "Parts cost (results from 0.11.0) puts the cooling parts' cost per pack across instead: the middle of its low–high range in pounds. The stepped line is then the front for cost and energy, drawn as the study's own is: from the designs that pass, less any that failed the worst-case resistance check. Only designs on the mass front are re-checked, so a design on the cost front may not have been.",
    ],
  },
  table: {
    line: "Every design with its numbers. Sort by any column, or choose a row to find it on the chart.",
    more: [
      "Peak is the hottest any cell gets; in-cell spread is the largest difference inside a cell; cell to cell, between the hottest and coolest cells at the same moment; ready again, the time to recover. A design that fails says which limit it missed.",
      "Parts is the cost of the cooling parts for the whole pack, as a low–high range in pounds: aluminium, coolant, interface, the filler and the pump, fan or chiller. With running adds the electricity for the fans, pumps and chiller over the years of the life estimate, the duty once a day. Neither counts the cells, housing, labour or heaters. Each price, its source and which ones are assumptions are in the docs (COST.md); the ranges are wide where the public prices are thin.",
      "A cold study (results from 0.11.1) adds the heater, when the cells were first warm (minutes from the start), and the energy spent warming them, for the pack. The pack keeps its heat in the cold: the liquid loop bypasses the radiator and the fans stay off until the cells or coolant pass 30 °C. Recovery is reported, not required. See the docs (COLD.md).",
    ],
  },
  pcm_results: {
    line: "What the phase-change material adds: each PCM design against the same cooling with air in the gaps.",
    more: [
      "Each row compares a PCM design with its twin: the same cooling, flow, chiller and gap, with air instead of PCM. So the difference is the PCM itself: how much lower the peak is, how much of the PCM melted, how much longer the pack takes to be ready again (the PCM has to freeze again), and the mass it adds.",
      "If a PCM never melts, its melting point is too high for this duty. If it melts right through, it ran out before the peak ended: more of it (a wider gap) or a higher melting point would hold out longer. Air cooling flows through the gaps, so it has no PCM twin.",
    ],
  },
  how_sure: {
    line: "A pick made at one set of inputs may not hold at another. This shows which ones do.",
    more: [
      "The study's own run uses one value for every input. Here, every design that passed was run again under many random draws of the inputs PackTherm is least sure of, all moving together, and every design met the same draws. \"Passes\" is the share of draws in which a design met every limit. \"Still the pick\" is the share in which it would have been chosen again, among the designs that pass often enough to rely on.",
      "The ranges are judgements, not measured spreads, so these are shares of the draws, not the chance that a real pack passes. The answers also depend on how often a design must pass to compete.",
      "This is a finished result, not a live run: it takes close to an hour on two cores. To do it for your own study, add an uncertainty section to its study file and use the command line (docs, STUDY_FILES.md).",
    ],
  },
  notes: {
    line: "Warnings and assumptions to read before you use a result.",
    more: [
      "Warnings mark a study that goes beyond what a model was tested on, or a limit that no design can meet. Notes say what was assumed: for example, values filled in from the cell's chemistry.",
    ],
  },
} satisfies Record<string, Brief>;

export type BriefId = keyof typeof BRIEFS;
