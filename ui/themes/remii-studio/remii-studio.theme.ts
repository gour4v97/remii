// The remii-studio theme. `astryx experimental theme editor` wrote this file once and never changes it again.
// The checked settings live in remii-studio.settings.json and the generated remii-studio.settings.ts;
// change them with `astryx experimental theme editor set remii-studio ...`. Add your own changes below: they win over the settings.
import {defineTheme} from '@astryxdesign/core/theme';
import {remiiStudioSettings} from './remii-studio.settings';

export const remiiStudioTheme = defineTheme({
  extends: remiiStudioSettings,
  name: 'remii-studio',
});
