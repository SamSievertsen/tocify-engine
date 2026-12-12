# My digest settings

<!--
This file controls your weekly digest. Edit it right here on GitHub: click the
pencil icon, change things, then click 'Commit changes'. Text between these arrow
marks is a note to you and is ignored. After saving, run 'Weekly digest' in the
Actions tab to see the effect, or just wait for Monday.
-->

## Title

Weekly ToC Digest

## About

<!-- One or two sentences shown at the top of your digest page. -->
New papers on suicidality, intensive longitudinal data, and computational methods, scanned automatically each Monday and ranked against the [interests](interests.html) that drive this digest.

## Research description

<!-- The most important part. The AI reads this every week to judge relevance. -->
I am a psychological scientist studying suicidality, with a primary focus on pediatric and adolescent populations. My work centers on intensive longitudinal data (ILD), meaning ecological momentary assessment (EMA), digital phenotyping, passive sensing, wearables and biosensors. It also centers on the statistical and computational frameworks needed to model short-timescale risk processes from those data. Methodologically I care most about machine learning and dynamical systems modeling. That covers two things. First, substantive applications to suicide risk assessment, prediction, and intervention. Second, technical developments in those method families in their own right, even when the application domain is not suicide. Examples of the second: time series modeling, idiographic and person-specific modeling, early warning signal detection, state-space and nonlinear dynamics methods, just-in-time adaptive interventions (JITAI) and micro-randomized trial design, and the calibration, validation, and generalizability of clinical prediction models. I care about methodological rigor. External validation, replication, calibration, handling of class imbalance and rare events, measurement reliability, and honest reporting of predictive performance. I would rather see a well-validated null than an overfit headline.

## Journals

<!-- One per line. 'Full name | PubMed abbreviation' when the abbreviation is known. -->

## Sections

<!-- Papers are sorted into these, in this order of priority. Keywords help the right
     papers reach the AI. Minimum score: higher means fewer, stricter picks. -->

### Suicide & self-harm

Suicidal ideation, behavior, attempts, self-harm, NSSI, crisis services, means safety, suicide prevention or intervention, and suicide epidemiology. Boost heavily for pediatric and adolescent samples, and for intensive longitudinal or ML components.

Keywords: suicid, self-harm, self harm, self-injur, NSSI, crisis, overdose, means safety
Minimum score: 0.55
Maximum items: 20

### Intensive longitudinal & sensing

EMA and ESM, experience sampling, digital phenotyping, passive smartphone or wearable sensing, biosensors, actigraphy, measurement-burst designs, JITAI and micro-randomized trials, and real-time monitoring. Use this when the design is the story.

Keywords: ecological momentary, EMA, experience sampling, digital phenotyp, passive sensing, wearable, actigraph, smartphone, sensor, just-in-time, micro-randomiz, intensive longitudinal, real-time, measurement burst
Minimum score: 0.6
Maximum items: 15

### ML & dynamical systems methods

Machine learning, prediction modeling, dynamical systems, nonlinear time series, idiographic modeling, early warning signals, network psychometrics, longitudinal causal inference, calibration, validation and generalization. Use this when the method is the contribution, including strong methods work outside psychiatry that plausibly transfers to intensive longitudinal data.

Keywords: machine learning, deep learning, dynamical, time series, prediction model, predictive model, network analysis, idiographic, person-specific, state space, early warning, calibration, external validation, neural network, algorithm, bayesian
Minimum score: 0.65
Maximum items: 15

### Adjacent mental health, genetics & neurobiology

Good psychiatry, clinical psychology, or child and adolescent mental health work fitting none of the above; plus psychiatric genetics and neurobiology (GWAS, polygenic scores, gene-environment interaction, epigenetics, neuroimaging of adolescent development, biomarkers, and mechanistic work on stress, reward, or impulsivity systems relevant to self-harm risk). Genetics and neuroimaging need a human psychiatric or self-harm phenotype.

Keywords: GWAS, polygenic, genome-wide, epigenet, methylation, neuroimaging, MRI, biomarker, heritab, gene-environment, cortical, amygdala, HPA axis
Minimum score: 0.62
Maximum items: 8

## Keywords

<!-- Extra words and phrases that mark a paper as worth a look. -->
- suicide
- suicidal ideation
- suicidal behavior
- suicide attempt
- self-harm
- non-suicidal self-injury
- NSSI
- self-injurious
- crisis
- safety planning
- suicide prevention
- adolescent
- adolescence
- youth
- pediatric
- child
- teen
- ecological momentary assessment
- EMA
- experience sampling
- intensive longitudinal
- digital phenotyping
- passive sensing
- wearable
- biosensor
- actigraphy
- smartphone sensing
- real-time monitoring
- just-in-time adaptive intervention
- JITAI
- micro-randomized
- machine learning
- deep learning
- predictive model
- risk prediction
- prediction model
- classifier
- natural language processing
- large language model
- dynamical systems
- nonlinear dynamics
- early warning signal
- critical slowing
- state space
- time series
- idiographic
- person-specific
- network analysis
- multilevel model
- DSEM
- latent state
- calibration
- external validation
- generalizability
- class imbalance
- measurement burst
- mental health
- psychiatry
- depression
- mood

## Prioritize

<!-- What should push a paper's score up. -->
- Pediatric, adolescent, or youth samples.
- Intensive longitudinal designs: EMA, ESM, passive sensing, wearables, measurement burst.
- Machine learning and dynamical systems contributions, especially technical advances.
- External validation, replication, out-of-sample or multi-site performance.
- Honest handling of rare events, class imbalance, calibration, and uncertainty.
- Prospective designs and preregistration.
- Intervention and prevention trials, including JITAI and micro-randomized trials.

## Deprioritize

<!-- What should push a paper's score down. -->
- Cross-sectional, self-report-only studies with no methodological contribution.
- Small-N single-site studies presented as predictive breakthroughs.
- Papers reporting only AUC, with no calibration or external validation, when framed as clinically actionable.
- Pharmacology, immunology, or molecular work with no link to psychiatric phenotypes.

## PubMed searches

<!-- 'Name | PubMed query'. Test a query at pubmed.ncbi.nlm.nih.gov first. -->
- Suicide + youth | (suicide[MeSH Terms] OR suicid*[tiab] OR "self-harm"[tiab] OR "self harm"[tiab] OR "self-injury"[tiab] OR "self-injurious"[tiab] OR NSSI[tiab]) AND (adolescen*[tiab] OR youth[tiab] OR pediatric[tiab] OR paediatric[tiab] OR child*[tiab] OR teen*[tiab])
- Suicide + intensive longitudinal | (suicid*[tiab] OR "self-harm"[tiab] OR "self-injury"[tiab] OR NSSI[tiab]) AND ("ecological momentary"[tiab] OR "experience sampling"[tiab] OR "digital phenotyping"[tiab] OR "passive sensing"[tiab] OR wearable*[tiab] OR actigraph*[tiab] OR "intensive longitudinal"[tiab] OR "real-time monitoring"[tiab] OR smartphone[tiab] OR biosensor*[tiab])
- Suicide + machine learning | (suicid*[tiab] OR "self-harm"[tiab] OR "self-injury"[tiab] OR NSSI[tiab]) AND ("machine learning"[tiab] OR "deep learning"[tiab] OR "artificial intelligence"[tiab] OR "predictive model"[tiab] OR "prediction model"[tiab] OR "risk prediction"[tiab] OR "natural language processing"[tiab] OR "large language model"[tiab] OR algorithm*[tiab])
- EMA + mental health | ("ecological momentary assessment"[tiab] OR "experience sampling"[tiab] OR "digital phenotyping"[tiab] OR "passive sensing"[tiab] OR "intensive longitudinal"[tiab] OR "measurement burst"[tiab]) AND (depress*[tiab] OR anxiet*[tiab] OR psychiatr*[tiab] OR "mental health"[tiab] OR psychopatholog*[tiab])
- Dynamical systems + psychopathology | ("dynamical system"[tiab] OR "dynamical systems"[tiab] OR "early warning signal"[tiab] OR "early warning signals"[tiab] OR "critical slowing"[tiab] OR "nonlinear dynamics"[tiab] OR "state space model"[tiab] OR idiographic[tiab] OR "person-specific"[tiab] OR "network analysis"[tiab]) AND (psychopatholog*[tiab] OR psychiatr*[tiab] OR "mental health"[tiab] OR depress*[tiab] OR mood[tiab] OR suicid*[tiab])
- JITAI + adaptive trials | ("just-in-time adaptive intervention"[tiab] OR "just in time adaptive"[tiab] OR JITAI[tiab] OR "micro-randomized"[tiab] OR microrandomized[tiab] OR "sequential multiple assignment randomized"[tiab])
- Computational Psychiatry journal | "Comput Psychiatr"[Journal]
- Core suicide journals | "Suicide Life Threat Behav"[Journal] OR "Arch Suicide Res"[Journal] OR "Crisis"[Journal] OR "Death Stud"[Journal]
- Quant methods journals | "Behav Res Methods"[Journal] OR "Psychometrika"[Journal] OR "Multivariate Behav Res"[Journal] OR "Psychol Methods"[Journal] OR "Struct Equ Modeling"[Journal]
- Nature family safety net | ("Nat Mach Intell"[Journal] OR "NPJ Ment Health Res"[Journal] OR "Nat Ment Health"[Journal] OR "Nat Comput Sci"[Journal] OR "Nat Rev Psychol"[Journal] OR "Mol Psychiatry"[Journal] OR "Transl Psychiatry"[Journal] OR "Neuropsychopharmacology"[Journal]) AND (suicid*[tiab] OR "mental health"[tiab] OR psychiatr*[tiab] OR adolescen*[tiab] OR "machine learning"[tiab] OR "time series"[tiab] OR longitudinal[tiab] OR predict*[tiab])
- Blocked psychiatry journals | ("J Child Psychol Psychiatry"[Journal] OR "World Psychiatry"[Journal] OR "Am J Psychiatry"[Journal] OR "Psychiatr Serv"[Journal] OR "J Am Med Inform Assoc"[Journal]) AND (suicid*[tiab] OR "self-harm"[tiab] OR "self-injury"[tiab] OR adolescen*[tiab] OR youth[tiab] OR "machine learning"[tiab] OR "ecological momentary"[tiab] OR "digital phenotyping"[tiab] OR wearable*[tiab] OR predict*[tiab] OR longitudinal[tiab])

## Feeds

<!-- 'Name | web address of an RSS feed'. Optional. -->
- JMIR | https://www.jmir.org/feed/atom
- JMIR Mental Health | https://mental.jmir.org/feed/atom
- JMIR mHealth uHealth | https://mhealth.jmir.org/feed/atom
- JMIR Formative Res | https://formative.jmir.org/feed/atom
- JMIR Public Health Surveill | https://publichealth.jmir.org/feed/atom
- npj Digital Medicine | https://www.nature.com/npjdigitalmed.rss
- Lancet Digital Health | https://rss.sciencedirect.com/publication/science/25897500
- Translational Psychiatry | https://www.nature.com/tp.rss
- Nature Mental Health | https://www.nature.com/natmentalhealth.rss
- npj Mental Health Research | https://www.nature.com/npjmentalhealth.rss
- Molecular Psychiatry | https://www.nature.com/mp.rss
- Neuropsychopharmacology | https://www.nature.com/npp.rss
- Nature Human Behaviour | https://www.nature.com/nathumbehav.rss
- JAMA Psychiatry | https://jamanetwork.com/rss/site_14/70.xml
- JAMA Network Open | https://jamanetwork.com/rss/site_214/187.xml
- JAMA Pediatrics | https://jamanetwork.com/rss/site_19/75.xml
- Lancet Psychiatry | https://rss.sciencedirect.com/publication/science/22150366
- JAACAP | https://rss.sciencedirect.com/publication/science/08908567
- J Adolescent Health | https://rss.sciencedirect.com/publication/science/1054139X
- Lancet Child Adolesc Health | https://rss.sciencedirect.com/publication/science/23524642
- J Affective Disorders | https://rss.sciencedirect.com/publication/science/01650327
- Behaviour Research and Therapy | https://rss.sciencedirect.com/publication/science/00057967
- Psychiatry Research | https://rss.sciencedirect.com/publication/science/01651781
- Clinical Psychological Science | https://journals.sagepub.com/action/showFeed?ui=0&mi=ehikzz&ai=2b4&jc=cpxa&type=etoc&feed=rss
- Adv Methods Pract Psych Sci | https://journals.sagepub.com/action/showFeed?ui=0&mi=ehikzz&ai=2b4&jc=ampa&type=etoc&feed=rss
- Biol Psychiatry CNNI | https://rss.sciencedirect.com/publication/science/24519022
- Biol Psychiatry GOS | https://rss.sciencedirect.com/publication/science/26671743
- Nature Machine Intelligence | https://www.nature.com/natmachintell.rss
- Nature Computational Science | https://www.nature.com/natcomputsci.rss
- Nature Reviews Psychology | https://www.nature.com/nrpsychol.rss
- Patterns | https://rss.sciencedirect.com/publication/science/26663899
- Trends Cogn Sci | https://rss.sciencedirect.com/publication/science/13646613
- Nature | https://www.nature.com/nature.rss
- Science | https://www.science.org/action/showFeed?type=etoc&feed=rss&jc=science
- Science Advances | https://www.science.org/action/showFeed?type=etoc&feed=rss&jc=sciadv
- PNAS Psych Cogn Sci | http://www.pnas.org/rss/Psychological_and_Cognitive_Sciences.xml
- Scientific Reports | https://www.nature.com/srep.rss
- medRxiv Psychiatry | http://connect.medrxiv.org/medrxiv_xml.php?subject=psychiatry_and_clinical_psychology
- medRxiv Health Informatics | http://connect.medrxiv.org/medrxiv_xml.php?subject=health_informatics
- medRxiv Pediatrics | http://connect.medrxiv.org/medrxiv_xml.php?subject=pediatrics
- arXiv stat.ME | http://export.arxiv.org/rss/stat.ME
- arXiv cs.LG | http://export.arxiv.org/rss/cs.LG

## Options

- Lookback days: 7
