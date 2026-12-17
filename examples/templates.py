from ruxcel import Template, Workbook

layout = Workbook.new()
order = layout.add_worksheet("Order")
order.write("A1", text="Order for {{ root.customer }}")
order.write_row("A2", ["Product", "Quantity"])
order.write("A3", text="{{#items}}")
order.write_row("A4", ["{{ item.name }}", "{{ item.quantity }}"])
order.write("A5", text="{{/items}}")

template = Template.compile(layout)
items = [{"name": "Pencils", "quantity": 12}, {"name": "Notebooks", "quantity": 4}]
workbook = template.render({"customer": "Ada", "items": items})
workbook.save("order.xlsx")

saved = Workbook.open_read("order.xlsx").worksheet("Order")
assert saved.cell("A1").value == "Order for Ada"
assert saved.cell("A3").value == "Pencils"
assert saved.cell("B4").number == 4
