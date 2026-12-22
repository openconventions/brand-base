"""The conformance report of the audit in Markdown."""



from .labels import localised_finding
from .text import table


def scope_cell(scope):
    return "*" if scope == "*" else ", ".join(scope)


def status_text(t, status):
    """A status of the report in the handbook's language; the JSON report keeps the English one."""
    if status.startswith("exception until "):
        return t("status_exception_until", date=status[len("exception until "):])
    key = "status_" + status.replace(" ", "_")
    return t(key) if key in t.base else status


def render_report(report, t, findings=None):
    """The conformance report in Markdown, with the labels of the handbook's language (t, a Locale);
    findings, the Finding items of the audit, give its findings and hints in that language too."""
    s, none, nothing = report["summary"], t("none"), t("report_nothing")
    if findings is None:
        rows = [[t(f"level_{i['level']}"), i["where"], i["message"], i.get("hint", "")]
                for i in report["findings"] if i["level"] in ("error", "warning")]
        notes = [[i["where"], i["message"]] for i in report["findings"] if i["level"] == "note"]
    else:
        rows = [[t(f"level_{item.level}"), item.where, *localised_finding(item, t)]
                for item in findings if item.level in ("error", "warning")]
        rows = [[*row[:3], row[3] or ""] for row in rows]
        notes = [[item.where, localised_finding(item, t)[0]] for item in findings if item.level == "note"]
    blocks = [
        f"# {t('report_title', organisation=report['organisation'])}",
        "\n".join([
            f"- {t('report_handbook')}: {report['release']['name']} {report['release']['version']}",
            f"- {t('report_catalogue')}: {report['standard']['name']} {report['standard']['version']}",
            f"- {t('report_packs')}: {', '.join(report['packs'])}",
            f"- {t('report_date')}: {report['date']}",
            f"- {t('report_result', errors=s['errors'], warnings=s['warnings'])}",
        ]),
        f"## {t('report_findings')}",
        table([t("report_level"), t("report_where"), t("report_finding"), t("report_hint")], rows)
        if rows else none,
        *([f"## {t('report_notes')}", table([t("report_where"), t("report_finding")], notes)] if notes else []),
        f"## {t('exceptions')}",
        table(
            [t("report_rule"), t("report_revision"), t("scope"), t("granted"), t("expires"), t("report_status"),
             t("reason")],
            [[e["rule"], e.get("revision", "-"), scope_cell(e["scope"]), e.get("granted", "-"), e.get("expires", "-"),
              status_text(t, e["status"]), e["reason"]] for e in report["exceptions"]],
        ) if report["exceptions"] else none,
        f"## {t('explanations')}",
        table([t("report_rule"), t("scope"), t("reason")],
              [[e["rule"], scope_cell(e["scope"]), e["reason"]] for e in report["explanations"]])
        if report["explanations"] else none,
        f"## {t('report_kit')}",
        table([t("report_component"), t("report_kind"), t("report_delivery"), t("report_licence"),
               t("report_implements"), t("report_replaces")],
              [[c["id"], c["kind"], c["delivery"], c["licence"] or t("report_release_licence"),
                ", ".join(c["implements"]) or "-", c["replaces"] or "-"] for c in report["components"]])
        if report["components"] else none,
    ]
    if report["repositories"]:
        blocks.append(f"## {t('report_repositories')}")
    for repo in report["repositories"]:
        pinned = repo["handbook"]
        pin = nothing if pinned is None else (
            f"{pinned['name']} {pinned['version']} "
            f"({t('report_verified') if pinned['verified'] else t('report_not_verified')})"
        )
        links = ", ".join(f"`{k['path']}` {status_text(t, k['status'])}" for k in repo["kit"])
        blocks += [
            f"### {repo['name']}",
            "\n".join([
                f"- {t('report_declaration')}: " + (f"{', '.join(repo['kind'])}, {repo['visibility']}"
                                                      if repo["kind"] else t("report_no_declaration")),
                f"- {t('report_pinned')}: {pin}",
                f"- {t('report_not_applying')}: {', '.join(repo['rules_not_applying']) or nothing}",
                f"- {t('report_org_explanations')}: {', '.join(repo['explanations']) or nothing}",
                f"- {t('report_org_exceptions')}: {', '.join(repo['exceptions']) or nothing}",
                f"- {t('report_params')}: " + (", ".join(
                    f"`{p['name']} = {p['value']}` {status_text(t, p['status'])}" for p in repo.get("params", []))
                    or nothing),
                f"- {t('report_kit_links')}: {links or nothing}",
                f"- {t('report_checks')}: "
                + (", ".join(f"`{c['component']}` {status_text(t, c['status'])}" for c in repo.get("checks", []))
                   or nothing),
            ]),
            table([t("report_rule"), t("report_level"), t("report_status"), t("reason")],
                  [[d["rule"], d["level"] or "?", status_text(t, d["status"]), d["reason"]]
                   for d in repo["deviations"]])
            if repo["deviations"] else t("report_no_deviations"),
        ]
    return "\n\n".join(blocks) + "\n"
