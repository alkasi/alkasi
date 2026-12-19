import { registerRootComponent } from 'expo';
import { I18nManager, Platform } from 'react-native';

import App from './App';

// التطبيق عربي: اتجاه من اليمين لليسار
I18nManager.allowRTL(true);
I18nManager.forceRTL(true);
if (Platform.OS === 'web' && typeof document !== 'undefined') {
  // forceRTL ما يأثر في المتصفح، فنضبط اتجاه الصفحة مباشرة
  document.documentElement.dir = 'rtl';
  document.documentElement.lang = 'ar';
}

registerRootComponent(App);
