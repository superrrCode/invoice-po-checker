import assert from 'node:assert/strict';import {qualify} from './dist/scoring.js';
const a={industry:'saas',employees:60,evidence:'Hiring support',source:'https://example.example/jobs'};
assert.equal(qualify(a).score,100);assert.equal(qualify({...a,evidence:''}).score,0);assert.equal(qualify({...a,source:'javascript:bad'}).score,0);assert.equal(qualify({...a,employees:501,industry:'other'}).score,55);console.log('4 browser scoring checks passed');
