import { mount } from 'svelte';
import '@fontsource/plus-jakarta-sans/400.css';
import '@fontsource/plus-jakarta-sans/500.css';
import '@fontsource/plus-jakarta-sans/600.css';
import '@fontsource/plus-jakarta-sans/700.css';
import '@fontsource/jetbrains-mono/500.css';
import '@astryxdesign/core/astryx.css';
import './themes/remii-studio/remii-studio.css';
import './app.css';
import App from './App.svelte';

mount(App, { target: document.getElementById('app') });
