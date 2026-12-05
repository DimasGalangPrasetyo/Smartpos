
document.addEventListener('DOMContentLoaded', () => {
    const buttons = document.querySelectorAll('.product-choice');
    const list = document.querySelector('#cart-items');
    const totalEl = document.querySelector('#cart-total');
    const dataEl = document.querySelector('#cart-data');
    const form = document.querySelector('#checkout-form');

    if (!buttons.length || !list || !totalEl || !dataEl) {
        return;
    }

    const cart = {};

    const money = (value) =>
        'Rp' + Number(value).toLocaleString('id-ID');

    function draw() {
        list.replaceChildren();

        let total = 0;
        const items = Object.values(cart);

        items.forEach((item) => {
            total += item.price * item.qty;

            const row = document.createElement('div');
            row.className =
                'cart-line d-flex justify-content-between align-items-center';

            const description = document.createElement('span');
            description.textContent = item.name;

            const detail = document.createElement('small');
            detail.className = 'd-block text-muted';
            detail.textContent =
                `${money(item.price)} × ${item.qty}`;

            description.append(detail);

            const removeButton = document.createElement('button');
            removeButton.type = 'button';
            removeButton.className =
                'btn btn-sm btn-outline-danger';
            removeButton.dataset.remove = item.id;
            removeButton.textContent = '×';
            removeButton.setAttribute(
                'aria-label',
                `Hapus ${item.name} dari keranjang`
            );

            row.append(description, removeButton);
            list.append(row);
        });

        if (items.length === 0) {
            const emptyMessage = document.createElement('p');
            emptyMessage.className = 'text-muted';
            emptyMessage.textContent = 'Belum ada produk.';
            list.append(emptyMessage);
        }

        totalEl.textContent = money(total);

        dataEl.value = items
            .map((item) => `${item.id}:${item.qty}`)
            .join(',');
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
                    stock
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

    if (form) {
        form.addEventListener('submit', (event) => {
            if (Object.keys(cart).length === 0) {
                event.preventDefault();
                alert('Keranjang masih kosong.');
            }
        });
    }

    draw();
});
