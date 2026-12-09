import { readFileSync } from "node:fs";
import { env } from "node:process";
import { fileURLToPath } from "node:url";
import { parseEnv } from "node:util";
import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";

import type { components } from "../src/api/generated";

const demoDefaults = parseEnv(
  readFileSync(new URL("../../backend/.env.example", import.meta.url), "utf8"),
);
const reviewComment = "D4.1 synthetic workflow verification.";
const testPhoto = fileURLToPath(
  new URL(
    "../../docs/demo/images/synthetic-lesion-example-02.png",
    import.meta.url,
  ),
);

type DemoLogin = "CLINICIAN" | "CLINIC_ADMIN" | "SECOND_CLINICIAN" | "STAFF";

function demoCredential(name: `DEMO_${DemoLogin}_${"EMAIL" | "PASSWORD"}`) {
  const value = env[name] ?? demoDefaults[name];
  if (!value) throw new Error(`Set ${name} for the local demo account.`);
  return value;
}

async function enterDemoCredentials(
  page: Page,
  account: DemoLogin = "CLINICIAN",
) {
  await page
    .getByLabel("Demo account email", { exact: true })
    .fill(demoCredential(`DEMO_${account}_EMAIL`));
  await page
    .getByLabel("Password", { exact: true })
    .fill(demoCredential(`DEMO_${account}_PASSWORD`));
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
}

async function signIn(page: Page) {
  await expect(page.getByRole("heading", { name: "Case history" })).toHaveCount(
    0,
  );
  await enterDemoCredentials(page);
  await expect(
    page.getByRole("heading", { name: "Case history" }),
  ).toBeVisible();
}

test("sign-up preview opens from sign-in and fits a narrow Arabic screen", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Sign up", exact: true }).click();
  await expect(page).toHaveURL(/\/register$/);
  const title = page.getByRole("heading", {
    name: "Create your clinic account",
  });
  await expect(title).toBeFocused();
  await expect(
    page.getByText(
      "Sign-up preview. Use a demo account to open the workspace.",
    ),
  ).toBeVisible();
  await expect(page.getByLabel("Clinic name")).toHaveValue("Example Clinic");
  await expect(page.getByLabel("Work email")).toBeDisabled();
  await expect(
    page.getByRole("button", { name: "Create account" }),
  ).toBeDisabled();
  await expect(
    page.getByRole("navigation", { name: "Clinic navigation" }),
  ).toHaveCount(0);

  await page.setViewportSize({ width: 360, height: 800 });
  await page.getByRole("button", { name: "Switch to Arabic" }).click();
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await expect(
    page.getByRole("heading", { name: "أنشئ حساب عيادتك" }),
  ).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    360,
  );
  await page.getByRole("link", { name: "تسجيل الدخول" }).click();
  await expect(
    page.getByRole("heading", { name: "تسجيل الدخول" }),
  ).toBeVisible();
});

test("keeps the intake fields aligned with the lesion size hint visible", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto("/cases");
  await signIn(page);
  await page.getByRole("button", { name: "New case", exact: true }).click();

  const controls = [
    page.getByRole("spinbutton", { name: "Age", exact: true }),
    page.getByRole("combobox", { name: "Sex", exact: true }),
    page.getByRole("spinbutton", { name: /^Lesion size/ }),
  ];
  const boxes = await Promise.all(
    controls.map(async (control) => {
      await expect(control).toBeVisible();
      return await control.evaluate((element) => {
        const { top, bottom } = element.getBoundingClientRect();
        return { top, bottom };
      });
    }),
  );
  for (const box of boxes.slice(1)) {
    expect(Math.abs(box.top - boxes[0].top)).toBeLessThan(1);
    expect(Math.abs(box.bottom - boxes[0].bottom)).toBeLessThan(1);
  }
  await expect(
    page.getByRole("combobox", { name: "Patient name", exact: true }),
  ).toHaveAccessibleDescription(/fictional patient by name/);
});

test("a clinician uploads a synthetic photo, saves a visit, and reviews the result", async ({
  page,
}) => {
  test.setTimeout(15 * 60_000);
  await test.step("Sign in as the seeded clinician", async () => {
    await page.goto("/cases");
    await signIn(page);
    await expect(
      page.getByRole("columnheader", { name: "Patient name" }),
    ).toBeVisible();
  });

  const caseId =
    await test.step("Upload an image and record its visit", async () => {
      await page.getByRole("button", { name: "New case", exact: true }).click();
      await page
        .getByRole("combobox", { name: "Patient name" })
        .selectOption({ label: "Omar Selim" });
      await expect(
        page.getByText(/The classifiers use the image only/),
      ).toBeVisible();
      await expect(
        page.getByRole("radio", { name: /^Sample (01|02)$/ }),
      ).toHaveCount(0);
      await page.getByRole("radio", { name: "Upload a photo" }).check();
      await page.getByLabel("Photo file").setInputFiles(testPhoto);
      await page.getByLabel("Visit date").fill("2026-01-08");
      await page.getByLabel("Examining doctor").fill("Dr. Demo");
      await page
        .getByLabel("Visit summary")
        .fill("Fictional Skin visit summary.");
      await page
        .getByLabel("Doctor’s prescription")
        .fill("Fictional Skin prescription.");
      await page.getByRole("spinbutton", { name: "Age" }).fill("37");

      const submission = page.waitForResponse(
        (response) =>
          response.request().method() === "POST" &&
          new URL(response.url()).pathname === "/api/v1/demo/cases/photo",
      );
      await page
        .getByRole("button", { name: "Save case", exact: true })
        .click();
      const response = await submission;
      expect(response.status()).toBe(201);
      const created: components["schemas"]["CaseSummary"] =
        await response.json();
      expect(created.status).toBe("processing");
      await expect(
        page.getByText("Case saved and queued for processing.", {
          exact: true,
        }),
      ).toBeVisible();
      return created.id;
    });

  const reference = caseId.slice(0, 8).toUpperCase();
  const caseLink = page.locator(`a[href="/cases?case=${caseId}"]`);
  const modelOutput = page.getByRole("region", { name: "Model output" });
  const review = page.getByRole("region", { name: "Clinician review" });
  const originalOutput =
    await test.step("Watch the queued prediction complete without a page reload", async () => {
      await expect(caseLink).toHaveAttribute("href", `/cases?case=${caseId}`);
      await caseLink.click();
      await expect(
        page.getByRole("heading", { name: "Case results" }),
      ).toBeVisible();
      await expect(
        page.getByText("AI suggestion — requires clinician confirmation.", {
          exact: true,
        }),
      ).toBeVisible();
      const documentStartedAt = await page.evaluate(
        () => performance.timeOrigin,
      );
      await expect(
        modelOutput.getByText("The prediction is queued for processing."),
      ).toBeVisible();

      const diseaseStage = modelOutput.getByRole("heading", {
        name: "Skin disease group",
      });
      const predictionFailed = modelOutput.getByText(
        "Processing failed for this case.",
        { exact: true },
      );
      await expect(diseaseStage.or(predictionFailed)).toBeVisible({
        timeout: 12 * 60_000,
      });
      await expect(predictionFailed).toHaveCount(0);
      expect(await page.evaluate(() => performance.timeOrigin)).toBe(
        documentStartedAt,
      );
      await expect(
        modelOutput.getByText(/skin-disease-v2-[a-f0-9]+/),
      ).toBeVisible();
      await expect(
        modelOutput.getByRole("heading", { name: "Malignancy stage" }),
      ).toHaveCount(0);
      await expect(
        modelOutput.getByText(/raw, uncalibrated model scores/),
      ).toBeVisible();
      await expect(
        modelOutput.getByText(/Clinical performance is unverified/),
      ).toBeVisible();
      await expect(
        modelOutput.getByRole("heading", { name: "Lesion type stage" }),
      ).toBeVisible();
      await expect(
        modelOutput.getByText("Uncertainty flag", { exact: false }),
      ).toBeVisible();
      await expect(
        modelOutput.getByText(/^Model version /).first(),
      ).toBeVisible();

      const image = page.getByRole("img", {
        name: "Original synthetic case image",
      });
      await expect(image).toBeVisible();
      await expect
        .poll(() =>
          image.evaluate(
            (element) => (element as HTMLImageElement).naturalWidth,
          ),
        )
        .toBeGreaterThan(0);
      return await modelOutput.innerText();
    });

  await test.step("Save a separate clinician decision", async () => {
    await expect(
      review.getByText(/a practice decision for a synthetic case/),
    ).toBeVisible();
    await review
      .getByRole("combobox", { name: "Clinician decision" })
      .selectOption("inconclusive");
    await review
      .getByRole("textbox", { name: "Review comments" })
      .fill(reviewComment);
    await review.getByRole("button", { name: "Save clinician review" }).click();
    await expect(
      review.getByText("Mark inconclusive", { exact: true }),
    ).toBeVisible();
    await expect(
      review.getByText(reviewComment, { exact: true }),
    ).toBeVisible();
  });

  await test.step(`Verify saved history for ${caseId} after signing in again`, async () => {
    await page.getByRole("link", { name: "Back to saved cases" }).click();
    await page
      .getByRole("navigation", { name: "Clinic navigation" })
      .getByRole("button", { name: "Sign out" })
      .click();
    await signIn(page);
    await page
      .getByRole("searchbox", { name: "Search cases" })
      .fill(reference.toLowerCase());
    await page
      .getByRole("combobox", { name: "Status", exact: true })
      .selectOption("reviewed");
    const reviewedRow = page.getByRole("row").filter({ has: caseLink });
    await expect(
      reviewedRow.getByRole("cell", { name: "Reviewed", exact: true }),
    ).toBeVisible();
    await expect(
      reviewedRow.getByRole("link", { name: "Open case for Omar Selim" }),
    ).toBeVisible();
    await caseLink.click();
    const visit = page.getByRole("region", { name: "Visit details" });
    await expect(visit.getByText("Dr. Demo", { exact: true })).toBeVisible();
    await expect(
      visit.getByText("January 8, 2026", { exact: true }),
    ).toBeVisible();
    await expect(
      visit.getByText("Fictional Skin visit summary."),
    ).toBeVisible();
    await expect(visit.getByText("Fictional Skin prescription.")).toBeVisible();
    await expect(
      review.getByText(reviewComment, { exact: true }),
    ).toBeVisible();
    await expect(modelOutput).toHaveText(originalOutput, {
      useInnerText: true,
    });
  });
});

test("legacy Designs links require sign-in before opening Skin", async ({
  page,
}) => {
  await page.goto("/designs/dispatch");
  await expect(page).toHaveURL(/\/cases$/);
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Skin workspace" }),
  ).toHaveCount(0);
  await signIn(page);
  await expect(
    page.getByRole("heading", { name: "Skin workspace" }),
  ).toBeVisible();
  await expect(page.getByRole("link", { name: "Designs" })).toHaveCount(0);
});

test("pricing compares scan bundles and preserves the selection through sign-in", async ({
  page,
}) => {
  await page.goto("/pricing");
  await expect(
    page.getByRole("heading", { name: "Pricing", exact: true }),
  ).toBeVisible();
  await expect(page.getByRole("article")).toHaveCount(5);
  const single = page.getByRole("article", { name: "Single", exact: true });
  await expect(single.getByText("1 scan", { exact: true })).toBeVisible();
  await expect(single.getByText(/EGP\s+35$/)).toBeVisible();
  await expect(single.getByText("Private image storage")).toBeVisible();
  await expect(
    page.getByText(/exclude VAT|increase by 10%|clinic trial|per scan/i),
  ).toHaveCount(0);
  const growth = page.getByRole("article", { name: "Growth", exact: true });
  await expect(growth.getByText(/EGP\s+1,550/)).toBeVisible();
  await expect(growth.getByText("50 scans", { exact: true })).toBeVisible();
  await expect(growth.getByText("15 users", { exact: true })).toBeVisible();
  await expect(
    growth.getByText("50 GB storage", { exact: true }),
  ).toBeVisible();
  await expect(growth.getByText("AI photo prediction")).toBeVisible();
  await expect(growth.getByText("Patient and case records")).toBeVisible();
  await expect(
    growth.getByText("Doctor assignments and reviews"),
  ).toBeVisible();
  await growth.getByRole("link", { name: "Preview Growth bundle" }).click();
  await expect(
    page.getByRole("heading", { name: "Sign in", exact: true }),
  ).toBeVisible();
  await enterDemoCredentials(page, "CLINIC_ADMIN");
  const preview = page.getByRole("region", { name: "Bundle preview" });
  await expect(preview.getByText("Growth", { exact: true })).toBeVisible();
  await expect(preview.getByText(/EGP\s+1,550/)).toBeVisible();
  await expect(preview.getByText("50 scans", { exact: true })).toBeVisible();
  await expect(
    preview.getByText("50 GB storage", { exact: true }),
  ).toBeVisible();
  await expect(preview.getByText(/exclude VAT|per scan/i)).toHaveCount(0);
  await expect(
    page
      .getByRole("region", { name: "Current access" })
      .getByText("Paid demo access"),
  ).toBeVisible();
  await expect(page.getByText("Billing setup is pending.")).toBeVisible();
  await preview.getByRole("link", { name: "Compare bundles" }).click();
  await expect(growth).toBeVisible();

  await page.setViewportSize({ width: 360, height: 800 });
  await page.getByRole("button", { name: "Switch to Arabic" }).click();
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  const max = page.getByRole("article", { name: "القصوى", exact: true });
  await expect(max.getByText("سعة تخزين مخصصة")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    360,
  );
});

test("assigned doctors edit visit notes and review while other clinic staff can read", async ({
  page,
  browser,
  baseURL,
}) => {
  await page.goto("/");
  await enterDemoCredentials(page, "CLINIC_ADMIN");
  await page.getByRole("link", { name: "Clinic administration" }).click();
  await page
    .getByRole("combobox", { name: "Specialty", exact: true })
    .selectOption("primary_care");
  const assignment = page.getByRole("checkbox", {
    name: demoCredential("DEMO_SECOND_CLINICIAN_EMAIL"),
    exact: true,
  });
  await expect(assignment).toBeVisible();
  const alreadyAssigned = await assignment.isChecked();
  const doctorPage = await browser.newPage({ baseURL });
  const staffPage = await browser.newPage({ baseURL });
  let assignedByTest = false;

  try {
    await doctorPage.goto("/clinic-admin");
    await enterDemoCredentials(doctorPage, "SECOND_CLINICIAN");
    await expect(doctorPage.getByRole("alert")).toHaveText(
      "Only a clinic administrator can manage doctor assignments.",
    );
    await doctorPage.getByRole("link", { name: "All specialties" }).click();
    await doctorPage
      .getByRole("link", { name: "Primary Care", exact: true })
      .click();
    await doctorPage
      .getByRole("button", { name: "New case", exact: true })
      .click();
    const intake = doctorPage.getByRole("region", {
      name: "New case",
      exact: true,
    });
    const patient = `Synthetic Assignment ${Date.now().toString(36)}`;
    await intake
      .getByRole("button", { name: "Add patient", exact: true })
      .click();
    await intake.getByLabel("Fictional patient name").fill(patient);
    await intake
      .getByRole("button", { name: "Add patient", exact: true })
      .click();
    await expect(
      intake
        .getByRole("combobox", { name: "Patient name" })
        .locator("option:checked"),
    ).toHaveText(patient);
    await intake
      .getByRole("button", { name: "Save case", exact: true })
      .click();

    const caseLink = doctorPage.getByRole("link", {
      name: `Open case for ${patient}`,
    });
    await caseLink.click();
    const reviews = doctorPage.getByRole("region", {
      name: "Clinician review",
    });
    if (!alreadyAssigned) {
      await expect(
        reviews.getByText(
          "Only doctors assigned to this specialty can save a review.",
        ),
      ).toBeVisible();
      await expect(reviews.getByRole("combobox")).toHaveCount(0);
      await expect(
        doctorPage.getByRole("button", { name: "Edit visit notes" }),
      ).toHaveCount(0);
      assignedByTest = true;
      await assignment.click();
      await expect(assignment).toBeChecked();
      await expect(
        page.getByText("Assignment saved.", { exact: true }),
      ).toBeVisible();
      await doctorPage
        .getByRole("link", { name: "Back to saved cases" })
        .click();
      await caseLink.click();
    }
    const visit = doctorPage.getByRole("region", { name: "Visit details" });
    const editNotes = visit.getByRole("button", { name: "Edit visit notes" });
    await editNotes.click();
    await expect(visit.getByLabel("Visit summary")).toBeFocused();
    await visit
      .getByLabel("Visit summary")
      .fill("Fictional initial visit summary.");
    await visit
      .getByLabel("Doctor’s prescription")
      .fill("Fictional initial prescription.");
    await visit.getByRole("button", { name: "Save visit notes" }).click();
    await expect(visit.getByText("Visit notes saved.")).toBeVisible();

    await reviews
      .getByRole("combobox", { name: "Clinician decision" })
      .selectOption("decline");
    await reviews
      .getByRole("button", { name: "Save clinician review" })
      .click();
    await expect(
      reviews.getByText("Decline case", { exact: true }),
    ).toBeVisible();

    await editNotes.click();
    await expect(visit.getByLabel("Doctor’s prescription")).toHaveValue(
      "Fictional initial prescription.",
    );
    await visit
      .getByLabel("Visit summary")
      .fill("Fictional revised visit summary.");
    await visit.getByRole("button", { name: "Save visit notes" }).click();
    await expect(
      visit.getByText("Fictional revised visit summary."),
    ).toBeVisible();

    await staffPage.goto(doctorPage.url());
    await enterDemoCredentials(staffPage, "STAFF");
    const staffVisit = staffPage.getByRole("region", { name: "Visit details" });
    await expect(
      staffVisit.getByText("Fictional revised visit summary."),
    ).toBeVisible();
    await expect(
      staffVisit.getByText("Fictional initial prescription."),
    ).toBeVisible();
    await expect(
      staffPage.getByText("Decline case", { exact: true }),
    ).toBeVisible();
    await expect(
      staffPage.getByRole("button", { name: "Edit visit notes" }),
    ).toHaveCount(0);
    await expect(
      staffPage.getByRole("button", { name: "Save clinician review" }),
    ).toHaveCount(0);
    await staffPage.getByRole("link", { name: "View patient history" }).click();
    await staffPage.getByText("Visit notes", { exact: true }).click();
    await expect(
      staffPage.getByText("Fictional revised visit summary."),
    ).toBeVisible();
  } finally {
    if (assignedByTest) {
      await expect(assignment).toBeEnabled();
      if (await assignment.isChecked()) await assignment.click();
      await expect(assignment).not.toBeChecked();
      await expect(assignment).toBeEnabled();
    }
    await doctorPage.close();
    await staffPage.close();
  }
});

test("the specialty chooser is shown only while signed in", async ({
  page,
}) => {
  await page.goto("/");
  const chooser = page.getByRole("region", { name: "Choose a specialty" });
  const signInHeading = page.getByRole("heading", { name: "Sign in" });
  await expect(signInHeading).toBeVisible();
  await expect(chooser).toHaveCount(0);
  await enterDemoCredentials(page);
  await expect(chooser.getByRole("link")).toHaveCount(16);
  await expect(chooser.locator("svg.specialty-icon")).toHaveCount(16);
  const cards = chooser.getByRole("list").getByRole("link");
  await expect(cards).toHaveCount(16);
  await expect(cards.first()).toHaveAccessibleName("Skin Photo prediction");
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 900 });
    const cardSizes = await cards.evaluateAll((links) =>
      links.map((link) => {
        const { width, height } = link.getBoundingClientRect();
        return { width, height };
      }),
    );
    for (const dimension of ["width", "height"] as const) {
      const sizes = cardSizes.map((size) => size[dimension]);
      expect(Math.max(...sizes) - Math.min(...sizes)).toBeLessThan(1);
    }
  }
  await expect(signInHeading).toHaveCount(0);
  await page.getByRole("button", { name: "Clinic menu" }).click();
  await page
    .getByRole("navigation", { name: "Clinic navigation" })
    .getByRole("button", { name: "Sign out" })
    .click();
  await expect(signInHeading).toBeVisible();
  await expect(chooser).toHaveCount(0);
});

test("warns about existing patient names and allows a separate patient", async ({
  page,
}) => {
  const existing = {
    id: "00000000-0000-4000-8000-000000000111",
    display_label: "SYN-EXISTING",
    display_name: "Duplicate Example",
  };
  const separate = {
    ...existing,
    id: "00000000-0000-4000-8000-000000000222",
    display_label: "SYN-SEPARATE",
  };
  let patients = [existing];
  await page.route("**/api/v1/demo/patients", (route) =>
    route.fulfill({ json: patients }),
  );
  await page.route("**/api/v1/demo/cases/options?specialty=dental", (route) =>
    route.fulfill({
      json: {
        patients: [],
        sample_ids: [],
        metadata_schema: { properties: {} },
        max_photo_bytes: 0,
        image_mime_types: [],
        image_required: false,
        photo_slots_remaining: null,
        model_predictions_enabled: false,
      },
    }),
  );
  await page.route("**/api/v1/demo/cases/history?specialty=dental", (route) =>
    route.fulfill({ json: [] }),
  );
  await page.route("**/api/v1/demo/specialties/dental/patients", (route) => {
    patients = [existing, separate];
    return route.fulfill({ status: 201, json: separate });
  });

  await page.goto("/patients");
  await enterDemoCredentials(page);
  await page.getByRole("button", { name: "Add patient", exact: true }).click();
  const name = page.getByLabel("Fictional patient name");
  const warning = page.getByText(
    /A patient with this name is already registered/,
  );
  await name.fill("  duplicate   EXAMPLE  ");
  await expect(warning).toBeVisible();
  await name.fill("Duplicate Examples");
  await expect(warning).toHaveCount(0);

  await page.goto("/cases/dental");
  await enterDemoCredentials(page);
  const patientPanel = page.getByRole("region", {
    name: "Patients",
    exact: true,
  });
  const panelName = patientPanel.getByLabel("Fictional patient name");
  await panelName.fill(existing.display_name);
  await expect(
    patientPanel.getByText(/A patient with this name/),
  ).toBeVisible();
  await panelName.clear();
  await page.getByRole("button", { name: "New case", exact: true }).click();
  const intake = page.getByRole("region", { name: "New case", exact: true });
  await intake
    .getByRole("button", { name: "Add patient", exact: true })
    .click();
  await intake.getByLabel("Fictional patient name").fill(existing.display_name);
  await expect(
    intake.getByText(/A patient with this name is already registered/),
  ).toBeVisible();
  await intake
    .getByRole("button", { name: "Add patient", exact: true })
    .click();
  await expect(
    intake.getByRole("combobox", { name: "Patient name" }),
  ).toHaveValue(separate.id);

  await page.getByRole("button", { name: "Switch to Arabic" }).click();
  await page
    .getByRole("region", { name: "المرضى", exact: true })
    .getByLabel("اسم المريض الافتراضي")
    .fill(existing.display_name);
  await expect(page.getByText(/يوجد مريض مسجّل بهذا الاسم/)).toBeVisible();
});

test("specialty workspaces keep named patients and cases separate", async ({
  page,
}) => {
  const patientName = `Noor Example ${Date.now().toString(36)}`;
  await page.goto("/");
  const chooser = page.getByRole("region", { name: "Choose a specialty" });
  await enterDemoCredentials(page);
  await chooser.getByRole("link", { name: "Dental", exact: true }).click();
  await expect(page).toHaveURL(/\/cases\/dental$/);
  await expect(
    page.getByRole("heading", { name: "Case history" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "New case", exact: true }).click();
  const intake = page.getByRole("region", { name: "New case", exact: true });
  await intake.getByLabel("Examining doctor").fill("Dr. Example");
  await intake
    .getByRole("button", { name: "Add patient", exact: true })
    .click();
  await intake.getByLabel("Fictional patient name").fill(patientName);
  await intake
    .getByRole("button", { name: "Add patient", exact: true })
    .click();
  await expect(
    intake
      .getByRole("combobox", { name: "Patient name" })
      .locator("option:checked"),
  ).toHaveText(patientName);
  await expect(intake.getByLabel("Examining doctor")).toHaveValue(
    "Dr. Example",
  );
  const directory = page.getByRole("region", { name: "Patients" });
  await expect(directory.getByText(patientName, { exact: true })).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Upload a photo" }),
  ).toHaveCount(0);
  await page.getByRole("button", { name: "Save case", exact: true }).click();
  const caseLink = page.getByRole("link", {
    name: `Open case for ${patientName}`,
  });
  await expect(caseLink).toBeVisible();
  await caseLink.click();
  await expect(
    page.getByRole("heading", { name: "Case details" }),
  ).toBeVisible();
  await expect(page.getByText("Dr. Example", { exact: true })).toBeVisible();
  const caseQuery = new URL(page.url()).search;
  await page.getByRole("link", { name: "All specialties" }).click();
  await chooser.getByRole("link", { name: "Brain MRI", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Brain MRI workspace" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Case history" }),
  ).toBeVisible();
  await expect(page.getByText(patientName, { exact: true })).toHaveCount(0);
  await page.goto(`/cases/brain_mri${caseQuery}`);
  await enterDemoCredentials(page);
  await expect(page.getByRole("alert")).toHaveText("This case is unavailable.");
});

test("a clinic patient keeps one timeline when a specialty card is hidden", async ({
  page,
  browser,
  baseURL,
}) => {
  const patientName = `Synthetic Timeline ${Date.now().toString(36)}`;
  const admin = await browser.newPage({ baseURL });
  await admin.goto("/clinic-admin");
  await enterDemoCredentials(admin, "CLINIC_ADMIN");
  const visibility = admin.getByRole("region", {
    name: "Specialty visibility",
  });
  const dentalCard = visibility.getByRole("checkbox", {
    name: "Dental",
    exact: true,
  });
  await expect(dentalCard).toBeVisible();
  const wasVisible = await dentalCard.isChecked();

  async function showDental(visible: boolean) {
    if ((await dentalCard.isChecked()) === visible) return;
    await dentalCard.setChecked(visible);
    await visibility.getByRole("button", { name: "Save specialties" }).click();
    await expect(
      visibility.getByText("Specialty visibility saved."),
    ).toBeVisible();
  }

  try {
    await showDental(true);
    await page.goto("/patients");
    await enterDemoCredentials(page);
    await page
      .getByRole("button", { name: "Add patient", exact: true })
      .click();
    await page.getByLabel("Fictional patient name").fill(patientName);
    await page
      .getByRole("button", { name: "Add patient", exact: true })
      .click();
    await expect(
      page.getByRole("heading", { name: patientName, exact: true }),
    ).toBeVisible();
    const timelineUrl = page.url();
    expect(timelineUrl).not.toContain(patientName);

    for (const [specialty, label, date] of [
      ["dental", "Dental", "2026-02-02"],
      ["chest", "Chest", "2026-03-05"],
    ]) {
      await page
        .getByLabel("Specialty for the new case")
        .selectOption(specialty);
      await page.getByRole("link", { name: "New case", exact: true }).click();
      await expect(
        page.getByRole("heading", { name: `${label} workspace` }),
      ).toBeVisible();
      await expect(
        page
          .getByRole("combobox", { name: "Patient name" })
          .locator("option:checked"),
      ).toHaveText(patientName);
      await page.getByLabel("Visit date").fill(date);
      await page.getByLabel("Examining doctor").fill(`Dr. ${label} Example`);
      await page
        .getByLabel("Visit summary")
        .fill(`Fictional ${label} visit summary.`);
      if (specialty === "dental") {
        await page
          .getByLabel("Doctor’s prescription")
          .fill("Fictional Dental prescription.");
      }
      await page
        .getByRole("button", { name: "Save case", exact: true })
        .click();
      await page
        .getByRole("link", { name: `Open case for ${patientName}` })
        .click();
      await page.getByRole("link", { name: "View patient history" }).click();
      await expect(page).toHaveURL(timelineUrl);
      await expect(
        page.getByText(`Dr. ${label} Example`, { exact: true }),
      ).toBeVisible();
    }

    await showDental(false);
    await page.getByRole("link", { name: "All specialties" }).click();
    const chooser = page.getByRole("region", { name: "Choose a specialty" });
    await expect(
      chooser.getByRole("link", { name: "Dental", exact: true }),
    ).toHaveCount(0);

    await page.getByRole("link", { name: "Patients", exact: true }).click();
    await page
      .getByRole("searchbox", { name: "Search patients by name or reference" })
      .fill(patientName);
    await page.getByRole("link", { name: new RegExp(patientName) }).click();
    await expect(page).toHaveURL(timelineUrl);
    const visits = page
      .getByRole("listitem")
      .filter({ has: page.getByRole("link", { name: "Open case" }) });
    await expect(visits).toHaveCount(2);
    await expect(visits.first()).toContainText("Dr. Chest Example");
    await expect(visits.last()).toContainText("Dr. Dental Example");
    await visits.last().getByText("Visit notes", { exact: true }).click();
    await expect(
      visits.last().getByText("Fictional Dental visit summary."),
    ).toBeVisible();
    await expect(
      visits.last().getByText("Fictional Dental prescription."),
    ).toBeVisible();
    await visits.first().getByText("Visit notes", { exact: true }).click();
    await expect(
      visits.first().getByText("Fictional Chest visit summary."),
    ).toBeVisible();
    await expect(
      visits.first().getByText("Doctor’s prescription", { exact: true }),
    ).toHaveCount(0);
    await visits.last().getByRole("link", { name: "Open case" }).click();
    await expect(
      page.getByText("Dr. Dental Example", { exact: true }),
    ).toBeVisible();
    await page.getByRole("button", { name: "Switch to Arabic" }).click();
    const visit = page.getByRole("region", { name: "تفاصيل الزيارة" });
    await expect(
      visit.getByText("ملخص الزيارة", { exact: true }),
    ).toBeVisible();
    await expect(
      visit.getByText("الوصفة الطبية", { exact: true }),
    ).toBeVisible();
    await expect(
      visit.getByText("Fictional Dental prescription."),
    ).toBeVisible();
  } finally {
    try {
      await showDental(wasVisible);
    } finally {
      await admin.close();
    }
  }
});

test("the sidebar keeps icon navigation in the collapsed desktop rail", async ({
  page,
}) => {
  await page.goto("/patients");
  const sidebar = page.getByRole("navigation", { name: "Clinic navigation" });
  await expect(sidebar).toHaveCount(0);
  await enterDemoCredentials(page, "CLINIC_ADMIN");
  await expect(sidebar.getByRole("link", { name: "Patients" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  await expect(sidebar.getByRole("button", { name: "Sign out" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Sign out" })).toHaveCount(1);
  expect(
    await sidebar.evaluate((navigation) => {
      const main = document.querySelector("main");
      return Boolean(
        main &&
        navigation.getBoundingClientRect().right <=
          main.getBoundingClientRect().left,
      );
    }),
  ).toBe(true);
  const main = page.locator("main");
  const expandedWidth = await main.evaluate((element) => element.clientWidth);
  const collapse = page.getByRole("button", { name: "Collapse sidebar" });
  const expand = page.getByRole("button", { name: "Expand sidebar" });
  await expect(collapse).toHaveAttribute("aria-expanded", "true");
  await collapse.press("Enter");
  await expect(expand).toBeFocused();
  await expect(expand).toHaveAttribute("aria-expanded", "false");
  await expect(sidebar.getByRole("link", { name: "Patients" })).toBeVisible();
  await expect(sidebar.getByText("Patients", { exact: true })).toBeHidden();
  expect(await main.evaluate((element) => element.clientWidth)).toBeGreaterThan(
    expandedWidth,
  );
  await sidebar.getByRole("link", { name: "All specialties" }).click();
  await expect(page).toHaveURL(/\/$/);
  await sidebar.getByRole("link", { name: "Patients" }).click();
  await expect(page).toHaveURL(/\/patients$/);
  await expect(expand).toHaveAttribute("aria-expanded", "false");
  await expand.press("Enter");
  await expect(sidebar.getByRole("link", { name: "Patients" })).toBeVisible();
  await sidebar.getByRole("link", { name: "Specialty visibility" }).click();
  await expect(page).toHaveURL(/\/clinic-admin#specialty-visibility$/);
  await expect(
    page.getByRole("heading", { name: "Specialty visibility" }),
  ).toBeFocused();
  await sidebar.getByRole("link", { name: "Doctor assignments" }).click();
  await expect(page).toHaveURL(/\/clinic-admin#doctor-assignments$/);
  await expect(
    page.getByRole("heading", { name: "Doctor assignments" }),
  ).toBeFocused();

  await collapse.click();
  await expect(expand).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("button", { name: "Switch to Arabic" }).click();
  const menu = page.getByRole("button", { name: "قائمة العيادة" });
  await expect(menu).toHaveAttribute("aria-expanded", "false");
  await menu.click();
  await expect(menu).toHaveAttribute("aria-expanded", "true");
  const mobileSidebar = page.getByRole("navigation", {
    name: "التنقل في العيادة",
  });
  await expect(mobileSidebar).toBeVisible();
  await mobileSidebar
    .getByRole("link", { name: "المرضى", exact: true })
    .click();
  await expect(page).toHaveURL(/\/patients$/);
  await expect(menu).toHaveAttribute("aria-expanded", "false");
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await page.setViewportSize({ width: 1280, height: 800 });
  const expandArabic = page.getByRole("button", {
    name: "توسيع الشريط الجانبي",
  });
  await expect(expandArabic).toHaveAttribute("aria-expanded", "false");
  await expect(
    mobileSidebar.getByRole("link", { name: "المرضى", exact: true }),
  ).toBeVisible();
  await expect(mobileSidebar.getByText("المرضى", { exact: true })).toBeHidden();
  await expandArabic.click();
  await expect(
    mobileSidebar.getByText("المرضى", { exact: true }),
  ).toBeVisible();
  expect(
    await mobileSidebar.evaluate((navigation) => {
      const main = document.querySelector("main");
      return Boolean(
        main &&
        navigation.getBoundingClientRect().left >=
          main.getBoundingClientRect().right,
      );
    }),
  ).toBe(true);
  await page.getByRole("button", { name: "طي الشريط الجانبي" }).click();
  await mobileSidebar.getByRole("button", { name: "تسجيل الخروج" }).click();
  await expect(
    page.getByRole("heading", { name: "تسجيل الدخول", exact: true }),
  ).toBeVisible();
  await expect(mobileSidebar).toHaveCount(0);
});
