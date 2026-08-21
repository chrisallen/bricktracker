// Name/keyword search for Rebrickable sets, shared by the Add Set and
// Wishlist pages. Picking a result only fills the existing set-number
// input - it never auto-submits - so each page's own Add flow (Socket.IO
// for Add Set, a plain form POST for Wishlist) stays untouched.
(() => {
    class BrickRebrickableSearch {
        constructor(container) {
            this.container = container;
            this.targetInput = document.getElementById(container.dataset.targetInput);
            this.mode = container.dataset.mode;
            this.input = container.querySelector('[data-rebrickable-search-input]');
            this.theme = container.querySelector('[data-rebrickable-search-theme]');
            this.year = container.querySelector('[data-rebrickable-search-year]');
            this.button = container.querySelector('[data-rebrickable-search-button]');
            this.results = container.querySelector('[data-rebrickable-search-results]');

            // Search already stands in for the Add page's own "preview before
            // adding" step (the result card already shows the thumbnail/name),
            // so picking a result skips straight to import instead of making
            // the user confirm twice.
            this.noConfirmCheckbox = this.mode === 'add' ? document.getElementById('add-no-confirm') : null;

            if (!this.targetInput || !this.input || !this.button || !this.results) {
                return;
            }

            // Theme/year only take effect once Search is clicked (or Enter in
            // the text input) - picking one shouldn't fire a request on its own.
            this.button.addEventListener('click', () => this.search(1));

            this.input.addEventListener('keyup', (e) => {
                if (e.key === 'Enter') {
                    this.search(1);
                }
            });

            // Delegated so it survives the innerHTML swap on every search/page change
            this.results.addEventListener('click', (e) => this.handleResultsClick(e));
        }

        async search(page) {
            if (this.loading) {
                return;
            }

            const q = this.input.value.trim();
            const themeId = this.theme ? this.theme.value : '';
            const year = this.year ? this.year.value : '';

            if (q === '' && themeId === '' && year === '') {
                this.results.innerHTML = '';
                return;
            }

            this.setLoading(true);

            try {
                const response = await fetch(`/rebrickable/search-sets?q=${encodeURIComponent(q)}&theme_id=${encodeURIComponent(themeId)}&year=${encodeURIComponent(year)}&page=${page}&mode=${encodeURIComponent(this.mode)}`);
                if (!response.ok) {
                    throw new Error(`Response status: ${response.status}`);
                }
                this.results.innerHTML = await response.text();
                // Re-scan for the new result images, matching the same
                // pattern table.js uses after its own dynamic re-renders.
                baguetteBox.run('[data-lightbox]');
            } catch (error) {
                console.log(error.message);
                this.results.innerHTML = '<div class="alert alert-danger" role="alert"><i class="ri-alert-line"></i> Could not load search results. Try again.</div>';
            } finally {
                this.setLoading(false);
            }
        }

        setLoading(isLoading) {
            this.loading = isLoading;
            this.button.disabled = isLoading;

            if (this.theme) {
                this.theme.disabled = isLoading;
            }

            if (this.year) {
                this.year.disabled = isLoading;
            }

            if (isLoading) {
                this.results.innerHTML = '<div class="text-center text-muted p-3"><span class="spinner-border spinner-border-sm" aria-hidden="true"></span> <span class="visually-hidden" role="status">Loading...</span> Searching Rebrickable...</div>';
            }
        }

        handleResultsClick(e) {
            // Let baguetteBox handle its own click on the thumbnail without
            // also triggering the "pick this result" behavior below.
            if (e.target.closest('[data-lightbox]')) {
                return;
            }

            const pageButton = e.target.closest('[data-rebrickable-search-page]');
            if (pageButton) {
                if (!pageButton.disabled) {
                    this.search(parseInt(pageButton.dataset.rebrickableSearchPage, 10));
                }
                return;
            }

            // Discover results have two explicit actions instead of one
            // whole-card pick - "Add" opens the same queue modal Add Set's
            // own search uses, "Wishlist" is an immediate AJAX add (no
            // modal, matching the Wishlist page's own add flow).
            if (this.mode === 'discover') {
                const addButton = e.target.closest('[data-discover-add]');
                if (addButton) {
                    const card = addButton.closest('.rebrickable-search-result');
                    const modal = document.getElementById('discoverQueueModal');
                    if (modal && card && window.bootstrap) {
                        window.bootstrap.Modal.getOrCreateInstance(modal).show(card);
                    }
                    return;
                }

                const wishButton = e.target.closest('[data-discover-wish]');
                if (wishButton && window.discoverAddToWishlist) {
                    window.discoverAddToWishlist(wishButton);
                }
                return;
            }

            const card = e.target.closest('[data-rebrickable-search-pick]');
            if (!card) {
                return;
            }

            const warn = card.dataset.warn;
            if (warn && !window.confirm(warn)) {
                return;
            }

            // On Add Set, picking a result opens the queue modal (set its own
            // metadata, then queue it in the background) instead of filling
            // the single-item input - the Wishlist page has no such modal
            // and keeps its existing fill-the-input behavior.
            if (this.mode === 'add') {
                const modal = document.getElementById('addQueueModal');
                if (modal && window.bootstrap) {
                    window.bootstrap.Modal.getOrCreateInstance(modal).show(card);
                    return;
                }
            }

            this.targetInput.value = card.dataset.set;
            this.targetInput.scrollIntoView({ block: 'center' });
            this.targetInput.focus();

            if (this.noConfirmCheckbox) {
                this.noConfirmCheckbox.checked = true;
            }
        }
    }

    document.addEventListener('DOMContentLoaded', () => {
        document.querySelectorAll('[data-rebrickable-search]').forEach((container) => {
            new BrickRebrickableSearch(container);
        });
    });
})();
