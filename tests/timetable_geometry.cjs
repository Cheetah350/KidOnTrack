const assert=require('node:assert/strict');
const {timetableGrid}=require('../kidontrack/static/timetable.js');
let lines=['level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext'];
function word(t,x,y,w=30){lines.push([5,1,1,1,1,1,x,y,w,20,90,t].join('\t'))}
word('Monday',200,20,65);word('Tuesday',400,20,65);
word('08:00',20,90,52);word('09:00',85,90,52);
word('Math',215,90,45);word('French',405,90,60);
word('09:00',20,150,52);word('10:00',85,150,52);
word('English',210,150,55);word('Science',405,150,65);
assert.equal(timetableGrid(lines.join('\n')),'start\tend\tmon\ttue\n08:00\t09:00\tMath\tFrench\n09:00\t10:00\tEnglish\tScience');
assert.throws(()=>timetableGrid(''),/timetable_grid_unreadable/);
console.log('Timetable geometry PASS');
