# Process

## 00 sentence splitting
### for one category one part, run
```bash
python 00_sentence_splitter.py --category album --round_number 1 --entity_number 200 --part_number 9
```
### for n categories and n parts, run
```bash
"album","building","business","film","human_settlement","literary_work","musical_work_composition","organization","river" | ForEach-Object { $cat = $_; 1..10 | ForEach-Object { python 00_sentence_splitter.py --category $cat --round_number 1 --entity_number 200 --part_number $_ } }

"asteroid","chemical","gene","mountain" | ForEach-Object { $cat = $_; 1..10 | ForEach-Object { python 00_sentence_splitter.py --category $cat --round_number 1 --entity_number 200 --part_number $_ } }
```

## 01 triple sentence match
### for one category one part, run
```bash
python 01_match.py --category album --round 1 --entity_num 200 --part 9
```
### for one category and n parts, run
```bash
1..10 | ForEach-Object { python 01_match.py --category asteroid --round 1 --entity_num 200 --part $_ }
```

### for n categories and n parts, run
```bash
"album","building","business","film","human","human_settlement","literary_work","river" | ForEach-Object { $cat = $_; 1..10 | ForEach-Object { python 01_match.py --category $cat --round 1 --entity_num 200 --part $_ } }
"asteroid","chemical","gene","mountain" | ForEach-Object { $cat = $_; 1..10 | ForEach-Object { python 01_match.py --category $cat --round 1 --entity_num 200 --part $_ } }
```

## 02 generate user prompt
### for one category one part, run
```bash
python 02_gen_prompt.py --category album --round 1 --entity_num 200 --part 9
```

### for one category and n parts, run
```bash
1..10 | ForEach-Object { python 02_gen_prompt.py --category album --round 1 --entity_num 200 --part $_ }
```

### for n categories and n parts, run
```bash
"album","building","business","film","human","human_settlement","literary_work","river" | ForEach-Object { $cat = $_; 1..10 | ForEach-Object { python 02_gen_prompt.py --category $cat --round 1 --entity_num 200 --part $_ } }
"asteroid","chemical","gene","mountain" | ForEach-Object { $cat = $_; 1..10 | ForEach-Object { python 02_gen_prompt.py --category $cat --round 1 --entity_num 200 --part $_ } }
```



# Co-reference Resolution Limitation
1. complete sentence but missing information
> While still Prince of Wales, George IV of the United Kingdom had become obese through his huge banquets and copious consumption of alcohol, making him the target of ridicule on the rare occasions that he appeared in public; by 1797, his weight had reached .

2. unresolved coreference
> The city is famous of cherry blossom. 

3. output additional tokens
> **Content Chunk: **