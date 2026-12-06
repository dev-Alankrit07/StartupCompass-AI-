"use strict";

const navigation = document.querySelector(".navbar");
const navigationToggle = document.querySelector(".menu-toggle");
const navigationLinks = document.querySelector("#primary-links");

if (navigation && navigationToggle && navigationLinks) {
    navigation.classList.add("menu-enhanced");

    const closeNavigation = () => {
        navigation.classList.remove("is-menu-open");
        navigationToggle.setAttribute("aria-expanded", "false");
        navigationToggle.setAttribute("aria-label", "Open navigation menu");
    };

    navigationToggle.addEventListener("click", () => {
        const isOpen = navigation.classList.toggle("is-menu-open");
        navigationToggle.setAttribute("aria-expanded", String(isOpen));
        navigationToggle.setAttribute(
            "aria-label",
            isOpen ? "Close navigation menu" : "Open navigation menu"
        );
    });

    navigationLinks.addEventListener("click", (event) => {
        if (event.target.closest("a")) {
            closeNavigation();
        }
    });

    document.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && navigation.classList.contains("is-menu-open")) {
            closeNavigation();
            navigationToggle.focus();
        }
    });

    document.addEventListener("click", (event) => {
        if (
            navigation.classList.contains("is-menu-open") &&
            !navigation.contains(event.target)
        ) {
            closeNavigation();
        }
    });

    window.addEventListener("resize", () => {
        if (window.innerWidth > 860) {
            closeNavigation();
        }
    });
}
