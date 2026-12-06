
document.addEventListener("DOMContentLoaded", () => {
    const form = document.getElementById("ideaForm");
    const progressFill = document.getElementById("progressFill");
    const progressText = document.getElementById("progressText");
    const progressTrack = document.querySelector(".progress-track[role='progressbar']");
    const submitButton = document.getElementById("submitButton");

    if (!form) return;

    const requiredFields = [
        "name",
        "description",
        "target_customer",
        "problem",
        "solution"
    ];

    function updateProgress() {
        let completed = 0;

        requiredFields.forEach((fieldId) => {
            const field = document.getElementById(fieldId);

            if (field && field.value.trim().length > 0) {
                completed++;
            }
        });

        const percentage = (completed / requiredFields.length) * 100;

        progressFill.style.width = `${percentage}%`;
        progressTrack?.setAttribute("aria-valuenow", String(completed));
        progressText.textContent =
            `${completed} of ${requiredFields.length} required fields completed`;
    }

    requiredFields.forEach((fieldId) => {
        const field = document.getElementById(fieldId);

        if (field) {
            field.addEventListener("input", updateProgress);
        }
    });

    form.addEventListener("submit", (event) => {
        if (!form.checkValidity()) {
            event.preventDefault();
            form.reportValidity();
            return;
        }

        submitButton.disabled = true;
        submitButton.setAttribute("aria-busy", "true");
        submitButton.textContent = "Assessing Your Idea...";
    });

    updateProgress();
});
