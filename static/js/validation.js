document.addEventListener("DOMContentLoaded", () => {
    const picker = document.getElementById("ideaPicker");
    const ideaSelect = document.getElementById("ideaSelect");

    if (picker && ideaSelect) {
        ideaSelect.addEventListener("change", () => picker.requestSubmit());
    }

    document.querySelectorAll(".copy-button").forEach((button) => {
        button.addEventListener("click", async () => {
            const target = document.getElementById(button.dataset.copyTarget);
            const feedback = document.getElementById(button.dataset.feedback);

            if (!target || !feedback) return;

            const text = target.innerText.trim();
            if (!text) {
                feedback.textContent = "There is no content to copy.";
                feedback.classList.add("error");
                return;
            }

            try {
                if (navigator.clipboard && window.isSecureContext) {
                    await navigator.clipboard.writeText(text);
                } else {
                    const temporary = document.createElement("textarea");
                    temporary.value = text;
                    temporary.setAttribute("readonly", "");
                    temporary.style.position = "fixed";
                    temporary.style.opacity = "0";
                    document.body.appendChild(temporary);
                    temporary.select();
                    const copied = document.execCommand("copy");
                    temporary.remove();
                    if (!copied) throw new Error("Clipboard access was denied.");
                }

                feedback.textContent = "Copied to clipboard.";
                feedback.classList.remove("error");
            } catch (error) {
                feedback.textContent =
                    "Could not copy automatically. Select the text and copy it manually.";
                feedback.classList.add("error");
            }
        });
    });

    const previewButton = document.getElementById("toggleSurveyPreview");
    const surveyBuilder = document.getElementById("surveyCopy");
    const surveyPreview = document.getElementById("surveyPreview");

    if (previewButton && surveyBuilder && surveyPreview) {
        previewButton.addEventListener("click", () => {
            const showingPreview = previewButton.getAttribute("aria-pressed") === "true";
            previewButton.setAttribute("aria-pressed", String(!showingPreview));
            surveyBuilder.hidden = !showingPreview;
            surveyPreview.hidden = showingPreview;
            previewButton.textContent = showingPreview ? "Preview survey" : "Back to survey draft";
        });
    }

    const printButton = document.getElementById("printSurvey");
    if (printButton) {
        printButton.addEventListener("click", () => {
            document.body.classList.add("print-survey");
            window.addEventListener(
                "afterprint",
                () => document.body.classList.remove("print-survey"),
                { once: true }
            );
            window.print();
        });
    }
});
