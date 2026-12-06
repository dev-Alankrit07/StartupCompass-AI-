
document.addEventListener("DOMContentLoaded", () => {
    const ideaCards = document.querySelectorAll(".idea-card");

    // Add keyboard-friendly visual feedback to dashboard idea cards.
    ideaCards.forEach((card) => {
        card.addEventListener("focus", () => {
            card.classList.add("card-focused");
        });

        card.addEventListener("blur", () => {
            card.classList.remove("card-focused");
        });
    });

    // Confirm the dashboard has finished rendering.
    document.body.classList.add("dashboard-ready");
});
