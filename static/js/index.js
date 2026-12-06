
document.addEventListener("DOMContentLoaded", () => {
    // Smoothly scroll to the requested section when using an in-page link.
    document.querySelectorAll('a[href^="#"]').forEach((link) => {
        link.addEventListener("click", (event) => {
            const targetId = link.getAttribute("href");

            if (!targetId || targetId === "#") return;

            const target = document.querySelector(targetId);

            if (target) {
                event.preventDefault();
                target.scrollIntoView({
                    behavior: "smooth",
                    block: "start"
                });
            }
        });
    });

    // Reveal homepage cards as they enter the viewport.
    const cards = document.querySelectorAll(
        ".feature-card, .preview-card, .cta-section"
    );

    if ("IntersectionObserver" in window) {
        const observer = new IntersectionObserver(
            (entries, currentObserver) => {
                entries.forEach((entry) => {
                    if (entry.isIntersecting) {
                        entry.target.classList.add("is-visible");
                        currentObserver.unobserve(entry.target);
                    }
                });
            },
            { threshold: 0.12 }
        );

        cards.forEach((card) => {
            card.classList.add("reveal-on-scroll");
            observer.observe(card);
        });
    } else {
        cards.forEach((card) => {
            card.classList.add("is-visible");
        });
    }
});
