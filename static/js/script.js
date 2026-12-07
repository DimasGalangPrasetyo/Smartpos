
document.addEventListener('DOMContentLoaded', () => {
    const buttons = document.querySelectorAll('.product-choice');
    const list = document.querySelector('#cart-items');
    const totalEl = document.querySelector('#cart-total');
    const subtotalEl = document.querySelector('#cart-subtotal');
    const productDiscountEl = document.querySelector(
        '#product-discount-total'
    );
    const transactionDiscountEl = document.querySelector(
        '#transaction-discount-total'
    );
    const changeEl = document.querySelector('#payment-change');

    const dataEl = document.querySelector('#cart-data');
    const productDiscountDataEl = document.querySelector(
        '#product-discounts'
    );

    const form = document.querySelector('#checkout-form');
    const paymentInput = document.querySelector('#payment');

    const transactionDiscountType = document.querySelector(
        '#transaction-discount-type'
    );
    const transactionDiscountValue = document.querySelector(
        '#transaction-discount-value'
    );

    if (
        !list ||
        !totalEl ||
        !dataEl ||
        !productDiscountDataEl ||
        !form
    ) {
        return;
    }

    const cart = {};

    const money = (value) =>
        'Rp' + Number(value).toLocaleString('id-ID');

    function calculateDiscount(base, type, value) {
        if (type === 'NONE') {
            return 0;
        }

        if (!Number.isSafeInteger(value) || value < 0) {
            return 0;
        }

        if (type === 'PERCENT') {
            if (value < 1 || value > 100) {
                return 0;
            }

            return Math.floor((base * value + 50) / 100);
        }

        if (type === 'FIXED') {
            if (value > base) {
                return 0;
            }

            return value;
        }

        return 0;
    }

    function createElement(tag, className, text) {
        const element = document.createElement(tag);

        if (className) {
            element.className = className;
        }

        if (text !== undefined) {
            element.textContent = text;
        }

        return element;
    }

    function draw() {
        list.replaceChildren();

        const items = Object.values(cart);

        let grossSubtotal = 0;
        let productDiscountTotal = 0;
        let subtotalAfterProductDiscount = 0;

        const discountPayload = {};

        items.forEach((item) => {
            const gross = item.price * item.qty;

            const discountAmountPerUnit = calculateDiscount(
                item.price,
                item.discountType,
                item.discountValue
            );

            const lineDiscount = discountAmountPerUnit * item.qty;
            const lineSubtotal = gross - lineDiscount;

            grossSubtotal += gross;
            productDiscountTotal += lineDiscount;
            subtotalAfterProductDiscount += lineSubtotal;

            discountPayload[item.id] = {
                type: item.discountType,
                value: item.discountValue
            };

            const row = createElement(
                'div',
                'cart-line border rounded p-2 mb-3'
            );

            const header = createElement(
                'div',
                'd-flex justify-content-between align-items-start'
            );

            const description = createElement(
                'div',
                'fw-bold',
                item.name
            );

            const removeButton = createElement(
                'button',
                'btn btn-sm btn-outline-danger',
                'Hapus'
            );

            removeButton.type = 'button';
            removeButton.dataset.remove = item.id;

            header.append(description, removeButton);

            const quantityInfo = createElement(
                'small',
                'd-block text-muted mb-2',
                `${money(item.price)} x ${item.qty} = ${money(gross)}`
            );

            const discountLabel = createElement(
                'label',
                'form-label small mb-1',
                'Diskon produk'
            );

            const discountControls = createElement(
                'div',
                'row g-2 mb-2'
            );

            const typeColumn = createElement('div', 'col-5');
            const valueColumn = createElement('div', 'col-7');

            const typeSelect = createElement(
                'select',
                'form-select form-select-sm'
            );

            typeSelect.dataset.discountType = item.id;

            [
                ['NONE', 'Tidak ada'],
                ['PERCENT', 'Persentase (%)'],
                ['FIXED', 'Nominal (Rp)']
            ].forEach(([value, label]) => {
                const option = createElement('option', '', label);
                option.value = value;
                typeSelect.append(option);
            });

            typeSelect.value = item.discountType;

            const valueInput = createElement(
                'input',
                'form-control form-control-sm'
            );

            valueInput.type = 'number';
            valueInput.min = '0';
            valueInput.step = '1';
            valueInput.value = item.discountValue;
            valueInput.dataset.discountValue = item.id;
            valueInput.disabled = item.discountType === 'NONE';

            if (item.discountType === 'PERCENT') {
                valueInput.max = '100';
                valueInput.placeholder = '1-100';
            } else if (item.discountType === 'FIXED') {
                valueInput.max = String(item.price);
                valueInput.placeholder = 'Potongan per unit';
            } else {
                valueInput.placeholder = 'Nilai diskon';
            }

            typeColumn.append(typeSelect);
            valueColumn.append(valueInput);
            discountControls.append(typeColumn, valueColumn);

            const result = createElement(
                'div',
                'd-flex justify-content-between small'
            );

            const resultLabel = createElement(
                'span',
                'text-muted',
                'Subtotal setelah diskon'
            );

            const resultValue = createElement(
                'strong',
                '',
                money(lineSubtotal)
            );

            result.append(resultLabel, resultValue);

            row.append(
                header,
                quantityInfo,
                discountLabel,
                discountControls,
                result
            );

            list.append(row);
        });

        if (items.length === 0) {
            list.append(
                createElement(
                    'p',
                    'text-muted',
                    'Belum ada produk.'
                )
            );
        }

        const transactionType = transactionDiscountType.value;
        const transactionValue = Number(
            transactionDiscountValue.value
        );

        const transactionDiscount = calculateDiscount(
            subtotalAfterProductDiscount,
            transactionType,
            transactionValue
        );

        const finalTotal =
            subtotalAfterProductDiscount - transactionDiscount;

        if (subtotalEl) {
            subtotalEl.textContent = money(grossSubtotal);
        }

        if (productDiscountEl) {
            productDiscountEl.textContent = money(
                productDiscountTotal
            );
        }

        if (transactionDiscountEl) {
            transactionDiscountEl.textContent = money(
                transactionDiscount
            );
        }

        totalEl.textContent = money(finalTotal);

        const payment = Number(paymentInput?.value || 0);

        if (changeEl) {
            changeEl.textContent = money(
                Math.max(0, payment - finalTotal)
            );
        }

        dataEl.value = items
            .map((item) => `${item.id}:${item.qty}`)
            .join(',');

        productDiscountDataEl.value = JSON.stringify(
            discountPayload
        );
    }

    buttons.forEach((button) => {
        button.addEventListener('click', () => {
            const id = button.dataset.id;
            const stock = Number(button.dataset.stock);

            if (!cart[id]) {
                cart[id] = {
                    id,
                    name: button.dataset.name,
                    price: Number(button.dataset.price),
                    qty: 0,
                    stock,
                    discountType: 'NONE',
                    discountValue: 0
                };
            }

            if (cart[id].qty >= cart[id].stock) {
                alert('Jumlah produk melebihi stok yang tersedia.');
                return;
            }

            cart[id].qty += 1;
            draw();
        });
    });

    list.addEventListener('click', (event) => {
        const removeButton = event.target.closest('[data-remove]');

        if (!removeButton || !list.contains(removeButton)) {
            return;
        }

        delete cart[removeButton.dataset.remove];
        draw();
    });

    list.addEventListener('change', (event) => {
        const typeSelect = event.target.closest(
            '[data-discount-type]'
        );

        if (typeSelect) {
            const item = cart[typeSelect.dataset.discountType];

            if (!item) {
                return;
            }

            item.discountType = typeSelect.value;
            item.discountValue = 0;

            draw();
            return;
        }

        const valueInput = event.target.closest(
            '[data-discount-value]'
        );

        if (valueInput) {
            const item = cart[valueInput.dataset.discountValue];

            if (!item) {
                return;
            }

            item.discountValue = Number(valueInput.value);
            draw();
        }
    });

    transactionDiscountType.addEventListener('change', () => {
        transactionDiscountValue.value = '0';
        transactionDiscountValue.disabled =
            transactionDiscountType.value === 'NONE';

        if (transactionDiscountType.value === 'PERCENT') {
            transactionDiscountValue.max = '100';
            transactionDiscountValue.placeholder = '1-100';
        } else if (transactionDiscountType.value === 'FIXED') {
            transactionDiscountValue.removeAttribute('max');
            transactionDiscountValue.placeholder = 'Nominal diskon';
        }

        draw();
    });

    transactionDiscountValue.addEventListener('input', draw);
    paymentInput.addEventListener('input', draw);

    form.addEventListener('submit', (event) => {
        const items = Object.values(cart);

        if (items.length === 0) {
            event.preventDefault();
            alert('Keranjang masih kosong.');
            return;
        }

        for (const item of items) {
            const value = item.discountValue;

            if (!Number.isSafeInteger(value) || value < 0) {
                event.preventDefault();
                alert(`Nilai diskon produk ${item.name} tidak valid.`);
                return;
            }

            if (
                item.discountType === 'PERCENT' &&
                (value < 1 || value > 100)
            ) {
                event.preventDefault();
                alert(`Diskon persentase ${item.name} harus 1-100%.`);
                return;
            }

            if (
                item.discountType === 'FIXED' &&
                value > item.price
            ) {
                event.preventDefault();
                alert(
                    `Diskon nominal ${item.name} tidak boleh melebihi harga satuan.`
                );
                return;
            }
        }

        const transactionValue = Number(
            transactionDiscountValue.value
        );

        if (
            !Number.isSafeInteger(transactionValue) ||
            transactionValue < 0
        ) {
            event.preventDefault();
            alert('Nilai diskon transaksi tidak valid.');
            return;
        }

        if (
            transactionDiscountType.value === 'PERCENT' &&
            (transactionValue < 1 || transactionValue > 100)
        ) {
            event.preventDefault();
            alert('Diskon transaksi persentase harus 1-100%.');
            return;
        }

        if (
            transactionDiscountType.value === 'FIXED' &&
            transactionValue > Object.values(cart).reduce(
                (sum, item) => {
                    const discount = calculateDiscount(
                        item.price,
                        item.discountType,
                        item.discountValue
                    );

                    return sum + (
                        (item.price - discount) * item.qty
                    );
                },
                0
            )
        ) {
            event.preventDefault();
            alert('Diskon transaksi melebihi subtotal.');
            return;
        }

        const total = Number(
            totalEl.textContent.replace(/[^\d]/g, '')
        );

        if (Number(paymentInput.value) < total) {
            event.preventDefault();
            alert('Jumlah pembayaran kurang dari total transaksi.');
            return;
        }

        draw();
    });

    transactionDiscountValue.disabled = true;
    draw();
});
