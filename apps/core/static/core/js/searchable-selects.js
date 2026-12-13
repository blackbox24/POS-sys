(() => {
    const $ = window.jQuery;
    if (!$ || !$.fn.select2) {
        console.error("Searchable selects could not be initialized because Select2 is unavailable.");
        return;
    }

    const selector = "select:not([data-no-searchable-select])";

    function initializeSearchableSelects(root) {
        const selects = root.querySelectorAll ? Array.from(root.querySelectorAll(selector)) : [];
        if (root instanceof HTMLSelectElement && root.matches(selector)) {
            selects.unshift(root);
        }

        selects.forEach((select) => {
            if ($(select).hasClass("select2-hidden-accessible")) return;

            const blankOption = select.querySelector('option[value=""]');
            const modal = select.closest(".modal");
            const options = {
                allowClear: Boolean(blankOption && !select.multiple && !select.required),
                minimumResultsForSearch: 0,
                placeholder: select.dataset.placeholder || "Search options",
                width: "100%"
            };

            if (modal) options.dropdownParent = $(modal);
            $(select).select2(options);
        });
    }

    initializeSearchableSelects(document);

    const observer = new MutationObserver((mutations) => {
        mutations.forEach((mutation) => {
            mutation.addedNodes.forEach((node) => {
                if (node.nodeType === Node.ELEMENT_NODE) {
                    initializeSearchableSelects(node);
                }
            });
        });
    });

    document.querySelectorAll("[data-searchable-select-container]").forEach((container) => {
        observer.observe(container, { childList: true, subtree: true });
    });
})();
