// The only place with times. The scene (browser) and the score (node) both import it, so picture and sound cannot drift.
// 120 BPM: a beat is 0.5 s, a bar is 2 s. Put cuts and clicks on beats.
export const DUR = 14, FPS = 30;

export const SWITCH = 2; // the hook gives way to the switch
export const FLIP = [4, 4.75]; // the world turns over; the music drops at its end
export const CLICKS = [3, 7.5, 8.5];
export const FINALE = 10;
export const CUTS = [6.5, FINALE];

// [time, from, to]: values of the running total
export const TOTAL = [[CLICKS[1], 0, 350], [CLICKS[2], 350, 470]];
