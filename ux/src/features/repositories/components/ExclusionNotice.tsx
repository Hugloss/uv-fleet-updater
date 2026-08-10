import { useTranslation } from "react-i18next";

interface ExclusionNoticeProps {
  excluded: number;
}

export function ExclusionNotice({ excluded }: ExclusionNoticeProps) {
  const { t } = useTranslation();
  if (excluded === 0) return null;

  return (
    <section className="notice notice--scope">
      <strong>{t("exclusions.title", { count: excluded })}</strong>
      <p>{t("exclusions.message")}</p>
    </section>
  );
}
