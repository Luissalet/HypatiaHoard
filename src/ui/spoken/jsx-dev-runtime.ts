import { Fragment, jsxDEV as make } from 'react/jsx-dev-runtime';
import { spoken } from './say';

export { Fragment };

export const jsxDEV: typeof make = (type, props, key, isStatic, source, self) => make(type, spoken(type, props as Record<string, unknown>), key, isStatic, source, self);
