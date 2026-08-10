import { useTranslation } from "react-i18next";

import { PageHeading } from "@/components/common/PageHeading";

export function HelpPage({ onFleet }: { onFleet: () => void }) {
  const { t } = useTranslation();
  const sections = ["gettingStarted", "firstUpdate", "issues", "results", "review", "advanced", "troubleshooting"] as const;
  return <main className="page page--help"><PageHeading eyebrow={t("help.eyebrow")} title={t("help.title")} description={t("help.description")} action={<button className="button button--primary" type="button" onClick={onFleet}>{t("help.backToFleet")}</button>} /><section className="help-layout"><nav className="help-nav">{sections.map((section) => <button type="button" key={section} onClick={() => document.getElementById(`help-${section}`)?.scrollIntoView({ behavior: "smooth", block: "start" })}>{t(`help.sections.${section}.title`)}</button>)}</nav><div className="help-content">{sections.map((section) => <article id={`help-${section}`} className="help-article" key={section}><h2>{t(`help.sections.${section}.title`)}</h2><p>{t(`help.sections.${section}.body`)}</p>{section === "gettingStarted" ? <ol><li>{t("help.steps.add")}</li><li>{t("help.steps.select")}</li><li>{t("help.steps.check")}</li><li>{t("help.steps.fix")}</li><li>{t("help.steps.preview")}</li><li>{t("help.steps.update")}</li><li>{t("help.steps.review")}</li></ol> : null}{section === "issues" ? <div className="help-callout"><strong>{t("help.issueRule")}</strong><span>{t("help.issueRuleMessage")}</span></div> : null}</article>)}</div></section></main>;
}
