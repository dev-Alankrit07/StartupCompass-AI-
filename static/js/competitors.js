document.addEventListener("DOMContentLoaded", () => {
    const competitorChecks = Array.from(
        document.querySelectorAll('input[name="compare"]')
    );

    function enforceComparisonLimit(changed) {
        const selected = competitorChecks.filter((input) => input.checked);
        if (selected.length <= 6) return;

        changed.checked = false;
        const feedback = document.getElementById("compareFeedback");
        if (feedback) {
            feedback.textContent = "Compare up to six competitors at a time.";
        }
    }

    competitorChecks.forEach((input) => {
        input.addEventListener("change", () => enforceComparisonLimit(input));
    });

    document.querySelectorAll(".delete-trigger").forEach((button) => {
        button.addEventListener("click", (event) => {
            const isResearchNote = button.textContent.toLowerCase().includes("note");
            const message = isResearchNote
                ? "Remove this research note? This cannot be undone."
                : "Remove this competitor and its saved comparison data? This cannot be undone.";
            if (!window.confirm(message)) {
                event.preventDefault();
            }
        });
    });
});
