"""Cross-table checks sent to the worker sandbox alongside the file audit.

Only the standard library is available there. Roles follow the column schema,
never a project name, archive path, or known bill of materials.
"""

SCHEDULE_CHECKS = r'''
def _audit_schedules(archive):
    import csv
    import io
    import math
    import re
    from collections import defaultdict
    from decimal import Decimal

    issues, notes = [], []
    tables, documents = {}, []

    def label(s):
        return " ".join(str(s).split())[:72]

    def key(s):
        return re.sub(r"[^a-z0-9]+", "_", s.strip().lower()).strip("_")

    def number(s):
        # Bounded fixed-precision input. Reject exponent bombs, nonfinite
        # values and ambiguous thousands separators rather than coercing.
        s = s.strip().lstrip("$").strip()
        if not re.fullmatch(r"-?(?:[0-9]{1,12}|[0-9]{1,3}(?:,[0-9]{3}){1,3})(?:[.][0-9]{1,6})?", s):
            raise ValueError("unsupported number " + repr(label(s)))
        return Decimal(s.replace(",", ""))

    aliases = {"qty": "quantity", "type_id": "type_mark",
               "for_type_id": "for_type_mark", "item_code": "line_item",
               "unit_cost": "unit_price", "extended_cost": "extended_price",
               "uom": "unit"}
    roles = {
        "locations": {"type_mark", "condition", "count"},
        "totals": {"type_mark", "quantity"},
        "bill": {"line_item", "for_type_mark", "condition", "quantity", "unit_price", "extended_price"},
    }

    def parse():
        members = archive.infolist()
        # Avoid treating unrelated archives or large binary/text packages as schedules.
        if sum(m.filename.lower().endswith((".csv", ".tsv")) for m in members) < 2:
            return
        if len(members) > 256:
            raise ValueError("member limit")
        budget, row_budget = 6 * 1024 * 1024, 16000
        for member in members:
            fn = member.filename.lower()
            if member.is_dir() or not fn.endswith((".csv", ".tsv", ".md", ".txt")):
                continue
            if fn.endswith((".md", ".txt")) and member.file_size > min(256 * 1024, budget):
                continue  # Basis notes are advisory, not required to establish quantities.
            cap = min(budget, 2 * 1024 * 1024)
            if member.file_size > cap:
                raise ValueError("byte limit for " + label(fn))
            with archive.open(member) as fp:
                raw = fp.read(cap + 1)
            if len(raw) > cap:
                raise ValueError("byte limit for " + label(fn))
            budget -= len(raw)
            text = raw.decode("utf-8-sig", errors="replace" if fn.endswith((".md",".txt")) else "strict")
            if fn.endswith((".md", ".txt")):
                documents.append(text)
                continue
            reader = csv.reader(io.StringIO(text, newline=""),
                                delimiter="\t" if fn.endswith(".tsv") else ",", strict=True)
            raw_headers = next(reader, [])
            if len(raw_headers) > 64:
                raise ValueError("column limit for " + label(fn))
            headers = [aliases.get(key(h), key(h)) for h in raw_headers]
            matches = [role for role, required in roles.items() if required.issubset(headers)]
            if not matches:
                continue
            role = matches[0]
            if (len(matches) != 1 or len(set(headers)) != len(headers)
                    or role in tables):
                raise ValueError("ambiguous table roles or columns in " + label(fn))
            if role == "totals" and {"condition", "sheet", "grid_bay", "location"} & set(headers):
                continue  # Grouped schedule, not a unique grand total by mark.
            rows = []
            for row in reader:
                if not row or not any(c.strip() for c in row):
                    continue
                row_budget -= 1
                if row_budget < 0 or len(row) != len(headers):
                    raise ValueError("row limit or invalid width in " + label(fn))
                rows.append((reader.line_num, dict(zip(headers, (c.strip() for c in row)))))
            if not rows:
                raise ValueError("empty schedule " + label(fn))
            tables[role] = (label(member.filename), rows)

    def emit(message):
        if len(issues) < 10:
            issues.append("SCHEDULE: " + message)

    def count(row, col):
        v = number(row[col])
        if v < 0 or v != int(v):
            raise ValueError("non-integral or negative count")
        return int(v)

    try:
        parse()
        if "locations" not in tables or len(tables) < 2:
            return [], []

        source, rows = tables["locations"]
        by_mark, by_pair = defaultdict(int), defaultdict(int)
        for line, row in rows:
            mark, cond = row["type_mark"], row["condition"]
            if not mark or not cond:
                raise ValueError(f"missing mark or condition in {source}:{line}")
            n = count(row, "count")
            by_mark[mark] += n
            by_pair[mark, cond] += n
        if "totals" in tables:
            name, totals = tables["totals"]
            actual = {}
            for line, row in totals:
                mark = row["type_mark"]
                if not mark or mark in actual:
                    raise ValueError(f"ambiguous mark in {name}:{line}")
                actual[mark] = count(row, "quantity")
            for mark in sorted(set(actual) | set(by_mark)):
                expected, got = by_mark.get(mark, 0), actual.get(mark, 0)
                if expected != got:
                    emit(f"{label(mark)} totals disagree: {name}={got}, {source}={expected}")

        if "bill" not in tables:
            return issues, notes
        bill, rows = tables["bill"]
        # A separate purchase tier is only assumed when explicitly present.
        # A conventional one-tier bill may legitimately omit unpriced items.
        stock = ("purchase", "stock")
        if not any((key(x["for_type_mark"]), key(x["condition"])) == stock for _, x in rows):
            return issues, notes
        attributed, purchased = defaultdict(Decimal), defaultdict(Decimal)
        components, rates, units = defaultdict(lambda: defaultdict(Decimal)), defaultdict(set), defaultdict(set)
        basket = Decimal(0)
        for line, row in rows:
            mark, cond, item = row["for_type_mark"], row["condition"], row["line_item"]
            if not mark or not cond or not item:
                raise ValueError(f"missing bill key in {bill}:{line}")
            qty, rate, ext = (number(row[c]) for c in ("quantity", "unit_price", "extended_price"))
            if qty < 0 or rate < 0:
                raise ValueError(f"credits require separate review in {bill}:{line}")
            units[item].add(row.get("unit", "").casefold())
            rates[item].add(rate)
            if abs(qty * rate - ext) > Decimal("0.005"):
                emit(f"{bill}:{line} {label(item)} extended price {ext} differs from {qty} x {rate}")
            if (key(mark), key(cond)) == stock:
                purchased[item] += qty
            else:
                attributed[item] += qty
                components[mark, cond][item] += qty
                basket += ext

        if not components:
            return issues, notes + ["SCHEDULE: no attributable lines to compare with purchases"]
        # Corroborate that the bill and the location table refer to one scope.
        if not any(m in by_mark for m, c in components):
            return issues, notes + ["SCHEDULE: no shared marks between bill and locations"]
        for item in sorted(set(attributed) | set(purchased)):
            if len(units[item]) > 1:
                notes.append(f"SCHEDULE: check unit conversion for {label(item)}")
                continue
            need, bought = attributed[item], purchased[item]
            if bought < need:
                emit(f"{bill} {label(item)} purchased {bought} < attributed {need} before spares")
            if len(rates[item]) > 1:
                notes.append(f"SCHEDULE: verify multiple unit prices for {label(item)} against pricing tiers")
        for mark, cond in sorted(set(components) | set(by_pair)):
            parts = components.get((mark, cond), {})
            n = by_pair.get((mark, cond), 0)
            pair = f"{label(mark)} / {label(cond)}"
            if not n and any(parts.values()):
                emit(f"{bill} attributes {pair} without a positive count in {source}")
            elif n and not any(parts.values()):
                emit(f"{source} has {n} x {pair} but no positive attribution in {bill}")
            elif n > 1:
                # Multiple components per device are allowed. Without a
                # spec, divisibility alone cannot prove a valid assembly.
                counts = [int(v) for v in parts.values() if v and v == int(v)]
                if counts and len(counts) == len(parts):
                    common = math.gcd(*counts)
                    if common != n and len(notes) < 10:
                        notes.append(f"SCHEDULE: verify assembly multiplicities for {pair}: "
                                     f"{n} locations, component quantity GCD {common}")
        # A labelled amount is evidence of an asserted total. Other prose,
        # including an explicitly incomplete subtotal, stays advisory.
        totals = set()
        amount = re.compile(
            r"\bbasket[ \t]+total\b(?:[ \t]*\([^()\r\n]{1,96}\))?[ *:=\t-]{0,15}"
            r"(?:is[ \t]{1,8})?(?:USD[ \t]{0,8})?(?:\$[ \t]{0,8})?"
            r"([0-9][0-9,]{0,18}(?:[.][0-9]{1,6})?)(?![0-9,])", re.I)
        for doc in documents:
            for m in amount.finditer(doc):
                try:
                    totals.add(number(m.group(1)))
                except ValueError:
                    continue  # Ambiguous prose cannot invalidate the table arithmetic.
                if len(totals) > 1:
                    break
        if totals != {basket}:
            notes.insert(0, f"SCHEDULE: verify basket total against attribution rows only ({basket}); "
                         + ("no explicit basket total found" if not totals else "stated amounts differ"))
        notes.insert(0, f"SCHEDULE: compared {len(by_mark)} marks, {len(by_pair)} condition pairs, "
                     f"{len(attributed)} attributed items. Verify assembly eligibility, spares and cartons from sources.")
    except Exception as exc:
        # This audit is supplemental. A partial read cannot establish that a
        # missing row is a genuine omission, or certify a clean schedule.
        return [], ["SCHEDULE: reconciliation incomplete: " + label(exc)]
    return issues, notes[:12]
'''
