import assert from 'node:assert/strict';import {qualify} from './scoring.js';
const a={industry:'saas',employees:60,evidence:'Hiring support',source:'https://example.example/jobs'};
assert.equal(qualify(a).score,70);assert.equal(qualify({...a,evidence:''}).score,0);assert.equal(qualify({...a,source:'javascript:bad'}).score,0);assert.equal(qualify({...a,employees:501,industry:'other'}).score,25);console.log('4 browser scoring checks passed');
