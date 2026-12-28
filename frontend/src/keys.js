// Turns a KeyboardEvent.code, such as "KeyV" or "ControlLeft", into words.
export const keyName = (code) => code.replace(/^(Key|Digit)(?=.$)/, "").replace(/([a-z])([A-Z0-9])/g, "$1 $2");
