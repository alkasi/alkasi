import { registerRootComponent } from 'expo';
import { I18nManager } from 'react-native';

import App from './App';

// التطبيق عربي: اتجاه من اليمين لليسار
I18nManager.allowRTL(true);
I18nManager.forceRTL(true);

registerRootComponent(App);
