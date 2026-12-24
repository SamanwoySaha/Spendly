// main.js — students will add JavaScript here as features are built

// Stop forms marked data-single-submit from being sent twice.
document.querySelectorAll("form[data-single-submit]").forEach((form) => {
    const button = form.querySelector('[type="submit"]');

    form.addEventListener("submit", () => {
        button.disabled = true;
    });

    // Re-enable when the user comes back with the back button.
    window.addEventListener("pageshow", () => {
        button.disabled = false;
    });
});
