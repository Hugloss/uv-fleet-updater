import { useTranslation } from "react-i18next";

import { LocationManager } from "@/features/locations/components/LocationManager";

interface Props {
  locations: string[];
  actionsDisabled: boolean;
  onChanged: (locations: string[]) => void;
  onHelp: () => void;
}

export function FirstRunOnboarding({ locations, actionsDisabled, onChanged, onHelp }: Props) {
  const { t } = useTranslation();
  return <section className="onboarding-card">
    <div><span className="eyebrow">{t("onboarding.eyebrow")}</span><h1>{t("onboarding.title")}</h1><p>{t("onboarding.description")}</p></div>
    <ol className="onboarding-steps">
      <li className="onboarding-step onboarding-step--current"><span>1</span><div><strong>{t("onboarding.steps.folder.title")}</strong><small>{t("onboarding.steps.folder.message")}</small></div></li>
      <li className="onboarding-step"><span>2</span><div><strong>{t("onboarding.steps.check.title")}</strong><small>{t("onboarding.steps.check.message")}</small></div></li>
      <li className="onboarding-step"><span>3</span><div><strong>{t("onboarding.steps.update.title")}</strong><small>{t("onboarding.steps.update.message")}</small></div></li>
    </ol>
    <LocationManager locations={locations} actionsDisabled={actionsDisabled} onChanged={onChanged} />
    <button className="text-button" type="button" onClick={onHelp}>{t("onboarding.help")}</button>
  </section>;
}
