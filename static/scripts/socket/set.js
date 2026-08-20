// Set Socket class
class BrickSetSocket extends BrickSocket {
    constructor(id, path, namespace, messages, bulk=false, refresh=false) {
        super(id, path, namespace, messages, bulk);

        // Refresh mode
        this.refresh = refresh

        // Listeners
        this.add_listener = undefined;
        this.input_listener = undefined;
        this.confirm_listener = undefined;

        // Form elements (built based on the initial id)
        this.html_button = document.getElementById(id);
        this.html_input = document.getElementById(`${id}-set`);
        this.html_no_confim = document.getElementById(`${id}-no-confirm`);
        this.html_owners = document.getElementById(`${id}-owners`);
        this.html_purchase_date = document.getElementById(`${id}-purchase-date`);
        this.html_purchase_location = document.getElementById(`${id}-purchase-location`);
        this.html_purchase_price = document.getElementById(`${id}-purchase-price`);
        this.html_statuses = document.getElementById(`${id}-statuses`);
        this.html_storage = document.getElementById(`${id}-storage`);
        this.html_tags = document.getElementById(`${id}-tags`);
        this.html_description = document.getElementById(`${id}-description`);
        this.html_box_art = document.getElementById(`${id}-box-art`);

        // Card elements
        this.html_card = document.getElementById(`${id}-card`);
        this.html_card_set = document.getElementById(`${id}-card-set`);
        this.html_card_name = document.getElementById(`${id}-card-name`);
        this.html_card_image_container = document.getElementById(`${id}-card-image-container`);
        this.html_card_image = document.getElementById(`${id}-card-image`);
        this.html_card_footer = document.getElementById(`${id}-card-footer`);
        this.html_card_confirm = document.getElementById(`${id}-card-confirm`);
        this.html_card_dismiss = document.getElementById(`${id}-card-dismiss`);

        // Queue (search-picked sets, each carrying its own metadata snapshot
        // from the queue modal - independent of the page-level metadata
        // fields above, which manual/bulk entry keep using as before)
        this.queue = [];
        this.queue_processing_item = undefined;
        this.html_queue = document.getElementById(`${id}-queue`);
        this.html_queue_list = document.getElementById(`${id}-queue-list`);

        if (this.html_button) {
            this.add_listener = this.html_button.addEventListener("click", ((bricksocket) => (e) => {
                bricksocket.execute();
            })(this));

            this.input_listener = this.html_input.addEventListener("keyup", ((bricksocket) => (e) => {
                if (e.key === 'Enter') {
                    bricksocket.execute();
                }
            })(this))
        }

        if (this.html_card_dismiss && this.html_card) {
            this.html_card_dismiss.addEventListener("click", ((card) => (e) => {
                card.classList.add("d-none");
            })(this.html_card));
        }

        // Setup the socket
        this.setup();
    }

    // Clear form
    clear() {
        super.clear();

        if (this.html_card) {
            this.html_card.classList.add("d-none");
        }

        if (this.html_card_footer) {
            this.html_card_footer.classList.add("d-none");

            if (this.html_card_confirm) {
                this.html_card_footer.classList.add("d-none");
            }
        }
    }

    // Upon receiving a complete message
    complete(data) {
        super.complete(data);

        if (this.queue_processing_item) {
            this.queue_item_done(this.queue_processing_item, data);
            this.queue_processing_item = undefined;
        }

        if (this.bulk) {
            // Import the next set
            this.import_set(true, undefined, true);
        }

        // Deferred so this runs after the base class's own toggle(true) call
        // (socket.js's COMPLETE handler calls it right after this method
        // returns) - otherwise that re-enable would immediately undo the
        // toggle(false) below if another queued item starts right away.
        window.setTimeout(((bricksocket) => () => {
            bricksocket.process_next_queued();
        })(this), 0);
    }

    // Execute the action
    execute() {
        if (!this.disabled && this.socket !== undefined && this.socket.connected) {
            this.toggle(false);

            // Split and save the list if bulk
            if (this.bulk) {
                this.read_set_list();
            }

            if (this.bulk || this.refresh || (this.html_no_confim && this.html_no_confim.checked)) {
                this.import_set(true);
            } else {
                this.load_set();
            }
        }
    }

    // Upon receiving a fail message
    fail(data) {
        super.fail(data);

        if (this.queue_processing_item) {
            this.queue_item_failed(this.queue_processing_item, data);
            this.queue_processing_item = undefined;
        }

        if (this.bulk && this.html_input) {
            if (this.set_list_last_set !== undefined) {
                this.set_list.unshift(this.set_list_last_set);
                this.set_list_last_set = undefined;
            }

            this.html_input.value = this.set_list.join(', ');
        }

        // See the matching comment in complete() - deferred past the base
        // class's own toggle(true) call for the same reason.
        window.setTimeout(((bricksocket) => () => {
            bricksocket.process_next_queued();
        })(this), 0);
    }

    // Import a set
    import_set(no_confirm, set, from_complete=false) {
        if (this.html_input) {
            if (!this.bulk || !from_complete) {
                // Reset the progress
                if (no_confirm) {
                    this.clear();
                } else {
                    this.clear_status();
                }
            }

            // Grab from the list if bulk
            if (this.bulk) {
                set = this.set_list.shift()

                // Abort if nothing left to process
                if (set === undefined) {
                    // Clear the input
                    this.html_input.value = "";

                    // Settle the form
                    this.spinner(false);
                    this.toggle(true);

                    return;
                }

                // Save the pulled set
                this.set_list_last_set = set;
            }

            // Grab the owners
            const owners = [];
            if (this.html_owners) {
                this.html_owners.querySelectorAll('input').forEach(input => {
                    if (input.checked) {
                        owners.push(input.value);
                    }
                });
            }

            // Grab the purchase location
            let purchase_location = null;
            if (this.html_purchase_location) {
                purchase_location = this.html_purchase_location.value;
            }

            // Grab the storage
            let storage = null;
            if (this.html_storage) {
                storage = this.html_storage.value;
            }

            // Grab the tags
            const tags = [];
            if (this.html_tags) {
                this.html_tags.querySelectorAll('input').forEach(input => {
                    if (input.checked) {
                        tags.push(input.value);
                    }
                });
            }

            this.spinner(true);

            if (this.html_progress_bar) {
                this.html_progress_bar.scrollIntoView();
            }

            // Grab the purchase date
            let purchase_date = '';
            if (this.html_purchase_date) {
                purchase_date = this.html_purchase_date.value;
            }

            // Grab the purchase price
            let purchase_price = '';
            if (this.html_purchase_price) {
                purchase_price = this.html_purchase_price.value;
            }

            // Grab the statuses
            const statuses = [];
            if (this.html_statuses) {
                this.html_statuses.querySelectorAll('input').forEach(input => {
                    if (input.checked) {
                        statuses.push(input.value);
                    }
                });
            }

            // Grab the description/notes
            let description = '';
            if (this.html_description) {
                description = this.html_description.value;
            }

            // Grab the box art checkbox (sidecar cover override)
            let box_art = false;
            if (this.html_box_art) {
                box_art = this.html_box_art.checked;
            }

            this.socket.emit(this.messages.IMPORT_SET, {
                set: (set !== undefined) ? set : this.html_input.value,
                owners: owners,
                purchase_date: purchase_date,
                purchase_location: purchase_location,
                purchase_price: purchase_price,
                statuses: statuses,
                storage: storage,
                tags: tags,
                description: description,
                box_art: box_art,
                refresh: this.refresh
            });
        } else {
            this.fail("Could not find the input field for the set number");
        }
    }

    // Read metadata field values from a given id prefix's own DOM elements
    // (e.g. "queue" for the queue modal) - independent of the this.html_*
    // refs above, which stay bound to the page-level ("add") fields only.
    gather_metadata(prefix) {
        const owners = [];
        const owners_el = document.getElementById(`${prefix}-owners`);
        if (owners_el) {
            owners_el.querySelectorAll('input').forEach(input => {
                if (input.checked) {
                    owners.push(input.value);
                }
            });
        }

        const tags = [];
        const tags_el = document.getElementById(`${prefix}-tags`);
        if (tags_el) {
            tags_el.querySelectorAll('input').forEach(input => {
                if (input.checked) {
                    tags.push(input.value);
                }
            });
        }

        const statuses = [];
        const statuses_el = document.getElementById(`${prefix}-statuses`);
        if (statuses_el) {
            statuses_el.querySelectorAll('input').forEach(input => {
                if (input.checked) {
                    statuses.push(input.value);
                }
            });
        }

        const purchase_location_el = document.getElementById(`${prefix}-purchase-location`);
        const storage_el = document.getElementById(`${prefix}-storage`);
        const purchase_date_el = document.getElementById(`${prefix}-purchase-date`);
        const purchase_price_el = document.getElementById(`${prefix}-purchase-price`);
        const description_el = document.getElementById(`${prefix}-description`);
        const box_art_el = document.getElementById(`${prefix}-box-art`);

        return {
            owners: owners,
            purchase_date: purchase_date_el ? purchase_date_el.value : '',
            purchase_location: purchase_location_el ? purchase_location_el.value : null,
            purchase_price: purchase_price_el ? purchase_price_el.value : '',
            statuses: statuses,
            storage: storage_el ? storage_el.value : null,
            tags: tags,
            description: description_el ? description_el.value : '',
            box_art: box_art_el ? box_art_el.checked : false
        };
    }

    // Add a set (with its own metadata snapshot) to the background queue,
    // rendering it immediately and kicking off processing if nothing else
    // is currently importing.
    enqueue(set, metadata) {
        if (!this.html_queue_list) {
            return;
        }

        const element = document.createElement('li');
        element.className = 'list-group-item d-flex justify-content-between align-items-center';

        const label = document.createElement('span');
        label.textContent = set;

        const status = document.createElement('span');
        status.className = 'badge bg-secondary';
        status.textContent = 'Queued';

        element.append(label, status);
        this.html_queue_list.appendChild(element);

        if (this.html_queue) {
            this.html_queue.classList.remove('d-none');
        }

        this.queue.push({ set: set, metadata: metadata, element: element, status: status });

        this.process_next_queued();
    }

    // Start the next queued item, unless something else is already
    // importing (only one IMPORT_SET should ever be in flight at a time -
    // the server's progress counters are per-process, not per-request).
    process_next_queued() {
        if (this.disabled || this.queue.length === 0) {
            return;
        }

        const item = this.queue.shift();
        this.queue_processing_item = item;

        item.status.className = 'badge bg-info';
        item.status.textContent = 'Importing…';

        this.toggle(false);
        this.spinner(true);

        this.socket.emit(this.messages.IMPORT_SET, {
            set: item.set,
            owners: item.metadata.owners,
            purchase_date: item.metadata.purchase_date,
            purchase_location: item.metadata.purchase_location,
            purchase_price: item.metadata.purchase_price,
            statuses: item.metadata.statuses,
            storage: item.metadata.storage,
            tags: item.metadata.tags,
            description: item.metadata.description,
            box_art: item.metadata.box_art,
            refresh: false
        });
    }

    // A queued item's import completed successfully
    queue_item_done(item, data) {
        item.status.className = 'badge bg-success';
        item.status.textContent = 'Done';
    }

    // A queued item's import failed - offer a retry rather than silently
    // dropping it, since the metadata the user set for it isn't lost.
    queue_item_failed(item, data) {
        item.status.className = 'badge bg-danger';
        item.status.textContent = 'Failed';

        const message = document.createElement('small');
        message.className = 'text-danger ms-2';
        message.textContent = data.message || '';

        const retry = document.createElement('button');
        retry.type = 'button';
        retry.className = 'btn btn-sm btn-outline-secondary ms-2';
        retry.textContent = 'Retry';
        retry.addEventListener('click', ((bricksocket, set, metadata, element) => () => {
            element.remove();
            bricksocket.enqueue(set, metadata);
        })(this, item.set, item.metadata, item.element));

        item.element.append(message, retry);
    }

    // Load a set
    load_set() {
        if (this.html_input) {
            // Reset the progress
            this.clear()
            this.spinner(true);

            this.socket.emit(this.messages.LOAD_SET, {
                set: this.html_input.value
            });
        } else {
            this.fail("Could not find the input field for the set number");
        }
    }

    // Bulk: read the input as a list
    read_set_list() {
        this.set_list = [];

        if (this.html_input) {
            const value = this.html_input.value;
            // Split by comma, trim whitespace, and filter out empty strings
            this.set_list = value.split(",")
                .map((el) => el.trim())
                .filter((el) => el !== "")
        }
    }

    // Set is loaded
    set_loaded(data) {
        if (this.html_card) {
            this.html_card.classList.remove("d-none");

            if (this.html_card_set) {
                this.html_card_set.textContent = data["set"];
            }

            if (this.html_card_name) {
                this.html_card_name.textContent = data["name"];
            }

            if (this.html_card_image_container) {
                this.html_card_image_container.setAttribute("style", `background-image: url(${data["image"]})`);
            }

            if (this.html_card_image) {
                this.html_card_image.setAttribute("src", data["image"]);
                this.html_card_image.setAttribute("alt", data["set"]);
            }

            if (this.html_card_footer) {
                this.html_card_footer.classList.add("d-none");

                if (!data.download) {
                    this.html_card_footer.classList.remove("d-none");

                    if (this.html_card_confirm) {
                        if (this.confirm_listener !== undefined) {
                            this.html_card_confirm.removeEventListener("click", this.confirm_listener);
                        }

                        this.confirm_listener = ((bricksocket, set) => (e) => {
                            if (!bricksocket.disabled) {
                                bricksocket.toggle(false);
                                bricksocket.import_set(false, set);
                            }
                        })(this, data["set"]);

                        this.html_card_confirm.addEventListener("click", this.confirm_listener);

                        this.html_card_confirm.scrollIntoView();
                    }
                }
            }
        }
    }

    // Minifigure is loaded (when bulk adding minifigures through set socket)
    minifigure_loaded(data) {
        if (this.html_card) {
            this.html_card.classList.remove("d-none");

            if (this.html_card_set) {
                this.html_card_set.textContent = data["figure"];
            }

            if (this.html_card_name) {
                this.html_card_name.textContent = data["name"];
            }

            if (this.html_card_image_container) {
                this.html_card_image_container.setAttribute("style", `background-image: url(${data["image"]})`);
            }

            if (this.html_card_image) {
                this.html_card_image.setAttribute("src", data["image"]);
                this.html_card_image.setAttribute("alt", data["figure"]);
            }

            if (this.html_card_footer) {
                this.html_card_footer.classList.add("d-none");

                if (!data.download) {
                    this.html_card_footer.classList.remove("d-none");

                    if (this.html_card_confirm) {
                        if (this.confirm_listener !== undefined) {
                            this.html_card_confirm.removeEventListener("click", this.confirm_listener);
                        }

                        this.confirm_listener = ((bricksocket, figure) => (e) => {
                            if (!bricksocket.disabled) {
                                bricksocket.toggle(false);
                                // For minifigures, we use import_set with the figure number
                                bricksocket.import_set(false, figure);
                            }
                        })(this, data["figure"]);

                        this.html_card_confirm.addEventListener("click", this.confirm_listener);

                        this.html_card_confirm.scrollIntoView();
                    }
                }
            }
        }
    }

    // Setup the actual socket
    setup() {
        super.setup();

        if (this.socket !== undefined) {
            // Set loaded
            this.socket.on(this.messages.SET_LOADED, ((bricksocket) => (data) => {
                bricksocket.set_loaded(data);
            })(this));

            // Minifigure loaded (for bulk add with mixed sets/minifigures)
            if (this.messages.MINIFIGURE_LOADED) {
                this.socket.on(this.messages.MINIFIGURE_LOADED, ((bricksocket) => (data) => {
                    bricksocket.minifigure_loaded(data);
                })(this));
            }
        }
    }


    // Toggle clicking on the button, or sending events
    toggle(enabled) {
        super.toggle(enabled);

        if (this.html_button) {
            this.html_button.disabled = !enabled;
        }

        if (this.html_input) {
            this.html_input.disabled = !enabled;
        }

        if (!this.bulk && this.html_no_confim) {
            this.html_no_confim.disabled = !enabled;
        }

        if (this.html_owners) {
            this.html_owners.querySelectorAll('input').forEach(input => input.disabled = !enabled);
        }

        if (this.html_purchase_date) {
            this.html_purchase_date.disabled = !enabled;
        }

        if (this.html_purchase_location) {
            this.html_purchase_location.disabled = !enabled;
        }

        if (this.html_purchase_price) {
            this.html_purchase_price.disabled = !enabled;
        }

        if (this.html_statuses) {
            this.html_statuses.querySelectorAll('input').forEach(input => input.disabled = !enabled);
        }

        if (this.html_storage) {
            this.html_storage.disabled = !enabled;
        }

        if (this.html_tags) {
            this.html_tags.querySelectorAll('input').forEach(input => input.disabled = !enabled);
        }

        if (this.html_description) {
            this.html_description.disabled = !enabled;
        }

        if (this.html_card_confirm) {
            this.html_card_confirm.disabled = !enabled;
        }

        if (this.html_card_dismiss) {
            this.html_card_dismiss.disabled = !enabled;
        }
    }
}
