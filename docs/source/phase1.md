Project Documentation TemplateIT Department
## Abstract
Centralized identity management systems have long been criticized for their structural vul-
nerabilities,  including  single  points  of  failure,  large-scale  data  breaches,  and  the  lack  of  user
control over personal information.  With approximately 4.8 million identity records stolen daily
and over 1.1 billion people lacking verifiable proof of identity, the need for a more secure and
privacy-preserving alternative has become critical.  This project proposes a Blockchain-Based
Personal Digital Identity Management System built on the Self-Sovereign Identity (SSI) model,
which gives users full ownership and control over their digital credentials without relying on any
central authority.  The system utilizes Ethereum smart contracts for decentralized access con-
trol and credential verification, InterPlanetary File System (IPFS) for secure off-chain document
storage,  and SHA-256 hashing combined with digital signatures to ensure data integrity and
authenticity.  Users can register their identities,  receive verifiable credentials from authorized
issuers, and selectively grant or revoke verifier access through an intuitive web-based interface
integrated with MetaMask wallet authentication.  proposed system addresses prior limitations
by combining cryptographic privacy with a decentralized architecture that never stores personal
data directly on-chain.
Keywords:  Blockchain,  Self-Sovereign Identity,  Smart Contracts,  Digital Identity,  IPFS,
SHA-256, Ethereum, Decentralized Identity Management.
iv

Table of Contents
Certificate .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .i
Dedication .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .ii
Acknowledgement    .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .iii
Abstract .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .iv
## 1   INTRODUCTION1
1.1    Introduction .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .2
1.2    Problem and Motivation  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .4
1.3    Goals and Objectives .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .4
1.4    Study Scope .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .5
1.5    Study Plan and Schedule    .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .5
1.6    Organizing of the Chapters   .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .6
## 2   LITERATURE REVIEW7
2.1    Introduction .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .8
2.2    Background  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .8
2.2.1Traditional Digital Identity System.  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .8
2.2.2Blockchain Technology.  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .9
2.2.3smart contracts   .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .   11
2.2.4cryptography in blockchain  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .   12
2.2.4.1hash functions   .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .   12
2.2.4.2public-key cryptography .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .   12
2.2.4.3digital signatures .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .   13
2.2.5Self-Sovereign Identity (SSI) .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .   13
2.2.6On-Chain and Off-Chain Storage Mechanisms .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .   14
2.3    Related Work.  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .   15
2.4    Proposed System  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .   21
v

Project Documentation TemplateIT Department
2.5    Summary   .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .   22
## 3   METHODOLOGY23
3.1    Introduction .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .   24
3.2    Methodology Approach    .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .   24
3.2.1Type of Selected Method   .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .   24
3.3    System Architecture   .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .   29
3.4    System Design   .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .   29
3.4.1Use Case Diagram   .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .   30
3.4.2Sequence Diagram   .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .   30
3.4.3Applied Security Mechanisms  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .   34
3.4.3.1Application of Hashing in Credential Integrity   .  .  .  .  .  .  .  .  .  .   34
3.4.3.2Application of Digital Signatures in Credential Authenticity   .  .   34
3.4.3.3Access Control via Smart Contract    .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .   35
3.4.3.4Selective Disclosure   .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .   35
3.5    Summary   .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .   35
## Appendix A  Project Installation37
## References38
vi

List of Figures
1.1    Project  Timeline  Gantt  Chart  for  Blockchain-Based  Personal  Digital  Identity
Management System.    .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .6
2.1    Centralized Identity.   .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .9
2.2    Chain of Blocks.   .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .   10
2.3    SSI trust triangle and participant interactions.   .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .   14
2.4    Privacy Mechanisms of the Proposed System..  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .   21
3.1    System Architecture   .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .   29
3.2    Use Case Diagram   .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .   30
3.3    Flow A User Registration (Self-Issued).    .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .   31
3.4    Flow B Credential Issuance   .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .   31
3.5    Flow C Grant Verifier Access   .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .   32
3.6    Flow D Identity Verification.  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .   33
3.7    Flow E Revoke Verifier Access    .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .   33
vii

List of Tables
viii

## Abbreviations

## Chapter 1
## INTRODUCTION
## 1

Project Documentation TemplateIT Department
## INTRODUCTION
## 1.1    Introduction
Identity is now at the heart of almost every critical activity in the digital age, from accessing
healthcare and education to conducting financial transactions to communicating with govern-
ment agencies.  Being able to prove who you are, securely and reliably, is no longer a luxury
but a basic requirement of modern life.  In an increasingly interconnected world, the need for
a  robust,  privacy-preserving,  and  user-controlled  digital  identification  system  has  never  been
more pressing.
Traditionally, identity management has been handled through centralized systems in which per-
sonal data is collected, stored, and managed by a single authority such as a government agency,
bank,  or  corporate  entity.   While  these  systems  have  served  their  purpose  for  decades,  they
carry  serious  structural  weaknesses.   Recent  years  have  witnessed  a  significant  rise  in  cyber-
attacks  and  data  breaches  on  a  global  scale,  with  major  corporations  and  governments  alike
becoming frequent targets of cybercriminals.  According to cybersecurity reports,  the cost of
cybercrime globally exceeded eight trillion dollars in 2023,  and this figure is expected to rise
continuously in the coming years.  In light of this reality, it has become necessary to fundamen-
tally rethink the infrastructure of digital identity systems.  Because all user data is concentrated
in one repository, a single successful attack can expose the personal information of millions of
people simultaneously.  Users are also forced to repeatedly verify their identity across different
platforms, with little to no control over how their data is used or shared by third parties.  The
scale of the problem is alarming:  approximately 4.8 million identity records are stolen every
day, and over 1.1 billion people worldwide still lack any verifiable proof of legal identity [1].
Beyond  security  vulnerabilities,  centralized  identity  systems  raise  profound  concerns  around
privacy and trust.  When individuals interact with online services, they are routinely required
to  surrender  far  more  personal  information  than  is  strictly  necessary,  with  no  transparency
into how that data is subsequently stored, processed, or shared.  In many cases, personal data
becomes a commodity traded between organizations without the individual’s knowledge or con-
sent.  This erosion of privacy has fueled a growing distrust in digital institutions,  with users
increasingly skeptical about the safety of their personal information.  The lack of accountability
in centralized systems further compounds the problem, as individuals have no reliable mecha-
## 2

Project Documentation TemplateIT Department
nism to audit who has accessed their data or to demand its deletion.
These limitations have driven researchers and developers to explore decentralized alternatives.
Blockchain  technology  has  emerged  as  one  of  the  most  promising  solutions.    At  its  core,
blockchain is a distributed ledger that records transactions across a network of nodes, ensuring
that no single party has control over the data.  Once a record is added to the blockchain,  it
becomes immutable and transparent,  making it nearly impossible to alter without detection.
Combined with cryptographic mechanisms such as hashing and digital signatures, blockchain
provides a foundation for identity systems that are secure, verifiable, and resistant to tampering.
Several real-world organizations have already deployed blockchain-based identity solutions.
ION is Microsoft’s identity network built on the Bitcoin blockchain.  It allows users to create
and  control  their  own  digital  identifiers  without  a  central  authority.   The  Sovrin  Foundation
runs a global, blockchain-based network for self-sovereign identity, enabling individuals and or-
ganizations to share verifiable credentials while preserving privacy.  In healthcare, Guardtime
is one example of companies that have employed blockchain to protect patient identity records
and maintain the integrity of data shared across institutions.
At the regional level, Saudi Arabia’s Vision 2030 has placed digital transformation at the
core of the country’s agenda, understanding that a secure and efficient digital identity infras-
tructure is a must for accomplishing the country’s ambitious economic and social goals.  The
Kingdom has already made tremendous strides in this direction, with the National Digital Iden-
tity platform enabling residents to access over 300 government services electronically.  With the
Kingdom’s transition to a totally digital economy, the need for secure, privacy-enhancing and
user-controlled identification solutions is becoming even more critical.  Blockchain-based iden-
tification systems are an ideal enabler for this shift, offering a decentralized architecture that
supports the Kingdom’s pledge to data sovereignty and digital innovation.
The Self-Sovereign Identity (SSI) concept is the most user-centric evolution in digital iden-
tity management and its future ramifications are huge.  As SSI becomes more common, people
will not have to rely on one institution to prove that they exist in the digital world.  Govern-
ments and international organizations are starting to implement SSI as a model for national
digital identification programs, for cross-border verification, and for financial inclusion for the
## 3

Project Documentation TemplateIT Department
unbanked.   Analysts  foresee  strong  growth  in  the  worldwide  self-sovereign  identification  in-
dustry over the next decade, driven by rising legal pressure on data privacy and the growing
use of decentralized technologies in various sectors, including finance, healthcare, and education.
In view of these developments,  this project develops a Blockchain-Based Personal Digital
Identity Management System using the SSI model to overcome the limitations of traditional
identity schemes.  The system is based on Ethereum smart contracts for decentralized access
control, InterPlanetary File System (IPFS) for secure off-chain document storage, and SHA-256
hashing with digital signatures to ensure the integrity and authenticity of user credentials.
1.2    Problem and Motivation
Current digital identity systems rely on centralized architectures in which all user data is stored
and managed by a single authority.  This concentration of sensitive information creates a sin-
gle point of failure, exposing millions of records to potential breaches from a single successful
attack.  Beyond security risks, users have little to no control over their personal information,
which is frequently shared with third parties without their knowledge or consent.  Furthermore,
the lack of transparency in these systems leaves individuals with no reliable mechanism to audit
who has accessed their data or to demand its deletion.
These limitations motivate the need for a decentralized alternative.  Blockchain technology
addresses these challenges through a distributed architecture that eliminates single points of fail-
ure, cryptographic mechanisms that ensure data integrity and authenticity, and an immutable
ledger  that  transparently  records  all  transactions  without  relying  on  any  central  authority.
Combined with the SSI model, blockchain enables individuals to own, manage, and selectively
share their credentials without intermediaries, making it a well-suited foundation for the system
proposed in this project.
1.3    Goals and Objectives
The main aim of this project is to develop a blockchain-based personal digital identity manage-
ment system.  This system should achieve the following objectives:
Provide users with full ownership and control over their digital identities.
## 4

Project Documentation TemplateIT Department
Ensure secure storage and management of personal credentials using blockchain technology.
Remove the need for a central authority by adopting a decentralized architecture.
Allow users to selectively disclose their identity credentials to authorized parties only.
Protect user data integrity and authenticity through cryptographic techniques such as hash-
ing and digital signatures.
Provide an accessible and user-friendly interface suitable for all users.
## 1.4    Study Scope
In the proposed system, users will be able to create and manage their personal digital identities
without relying on any central authority.  The system is built on blockchain technology, where
all  identity-related  transactions  are  recorded  on  an  immutable  ledger,  ensuring  transparency
and tamper resistance.  Users interact with the system through smart contracts that enforce
access control and credential verification.  The system adopts SSI principles, giving users the
ability to share only the necessary parts of their identity when interacting with other parties.
This selective disclosure mechanism improves privacy and reduces the risk of unnecessary data
exposure.
1.5    Study Plan and Schedule
The project spans fourteen weeks, divided into five progressive phases as illustrated in Figure
1.1 .  Each phase builds upon the previous, ensuring a structured and systematic approach to
developing the proposed system.
## 5

Project Documentation TemplateIT Department
Figure 1.1:  Project Timeline Gantt Chart for Blockchain-Based Personal Digital Identity Man-
agement System.
1.6    Organizing of the Chapters
This project is divided into two phases. This document represents the first phase, which includes
the first three chapters as follows:
Chapter  One:   Introduction:   Provides  background  on  blockchain  technology  and  digital
identity, problem statement, motivation, objectives, scope, study plan, and project outline.
Chapter Two:  Literature Review:  Reviews existing research on traditional identity systems,
blockchain technology, smart contracts, cryptography (hash functions, public-key cryptography,
digital signatures), (SSI), and on-chain/off-chain storage mechanisms.  It also presents related
works from 2019 to 2025 and introduces the proposed system.
Chapter  Three:   Methodology:   Describes  the  Software  Development  Life  Cycle  (SDLC)
methodology,  functional  and  non-functional  requirements,  system  architecture,  use  case  and
sequence diagrams, and the security mechanisms applied including hashing, digital signatures,
smart contract access control, and selective disclosure.
The second phase will include implementation, testing, results, and conclusion chapters.
## 6

## Chapter 2
## LITERATURE REVIEW
## 7

Project Documentation TemplateIT Department
## LITERATURE REVIEW
## 2.1    Introduction
Digital identity management has become increasingly important as more people rely on online
services in their daily lives.  Current identity systems are mostly centralized, which creates se-
rious risks related to security, privacy, and user control.  This chapter reviews the key concepts
and technologies relevant to building a blockchain-based digital identity system, including tra-
ditional identity systems, blockchain technology, smart contracts, cryptography, Self-Sovereign
Identity,  and  storage  mechanisms.   Together,  these  topics  provide  the  foundation  needed  to
understand and justify the proposed system.
## 2.2    Background
To understand the value of a blockchain-based identity system, it is important to first look at
how digital identity is currently managed and why existing approaches fall short.  The following
subsections introduce the core technologies and concepts that this project builds upon, starting
with the limitations of traditional identity systems and moving through the technical building
blocks of the proposed solution.
## 2.2.1    Traditional Digital Identity System
The  research  paper  discusses  several  issues  associated  with  traditional  identity  management
systems that rely on a centralized model.  In these systems, personal data and digital identities
are  stored  in  centralized  databases,  creating  a  single  point  of  failure  (SPOF)  and  increasing
vulnerability to cyberattacks [2].  They also depend on Identity Providers that manage user au-
thentication and control large volumes of sensitive information, making them attractive targets
for  attackers  while  limiting  users  autonomy  over  their  own  data.   Such  centralization  signifi-
cantly raises the risk of large-scale data breaches that may result in the exposure or alteration
of millions of records [1].  Moreover, vulnerabilities within these centralized providers can lead
to identity theft, enabling attackers to impersonate users or gain unauthorized access to their
## 8

Project Documentation TemplateIT Department
accounts.  Users face limited control over how their personal information is accessed,  shared,
or withdrawn, which intensifies privacy concerns, particularly when third parties are involved.
Furthermore, maintaining multiple identities across different platforms increases the likelihood
of sensitive data exposure and weakens users’ overall control over their digital identity [2].
This figure shows the centralized identity model, where all user data is controlled by a single
authority.
## Figure 2.1:  Centralized Identity [1].
## 2.2.2    Blockchain Technology
Over the past decade, blockchain technology has emerged as one of the most consequential inno-
vations in the field of distributed computing, fundamentally redefining how trust, transparency,
and data integrity can be established in digital systems without dependence on a central author-
ity.  At its core, blockchain is a form of Distributed Ledger Technology (DLT), a decentralized
database that is replicated and synchronized across a network of participating nodes, each of
which maintains an identical and continuously updated copy of the shared record [3].  Unlike
traditional centralized databases, in which a single institution assumes full control over stored
data,  blockchain  distributes  this  responsibility  across  the  network,  eliminating  the  risk  of  a
single point of failure and significantly reducing vulnerability to manipulation or unauthorized
access [4].
The structural foundation of blockchain lies in its chain of cryptographically linked blocks, as
## 9

Project Documentation TemplateIT Department
depicted in Figure 2.2.  Each block contains a set of validated transaction records, a timestamp,
a cryptographic hash uniquely identifying the block, and the hash of the preceding block in the
chain.  This interdependency means that any attempt to retroactively alter the contents of a
block would produce a mismatch in its hash value, rendering all subsequent blocks invalid and
making the tampering immediately detectable across the network [5].
The integrity of this structure is further enforced through consensus mechanisms most notably
Proof of Work and Proof of Stake which require network participants to collectively agree on
the validity of each new block before it is permanently appended to the chain [4].
Figure 2.2:  Chain of Blocks.
The origins of blockchain technology can be traced to 2008, when an anonymous entity operating
under the pseudonym satoshi nakamoto published a seminal white paper proposing a peer-to-
peer electronic cash system that could function independently of any financial intermediary. The
subsequent launch of bitcoin in 2009 constituted the first operational implementation of this
architecture, demonstrating that decentralized, tamper-resistant record-keeping was not merely
theoretical  but  practically  achievable  at  scale  [5].   While  bitcoin  initially  attracted  attention
primarily as a novel digital currency, it was the underlying blockchain protocol that gradually
captured  broader  academic  and  industry  interest,  given  its  evident  potential  for  application
across a far wider range of contexts.
Since its inception, blockchain has undergone considerable evolution, expanding well beyond its
origins in cryptocurrency.  Researchers and practitioners have increasingly recognized its capac-
ity to serve as a trust-enabling infrastructure across diverse sectors.  In healthcare, blockchain
has been investigated as a means of securing patient records while facilitating authorized cross-
institutional data sharing. In supply chain management, it provides an immutable and auditable
trail of provenance that reduces the risk of fraud and counterfeiting.  In governance, blockchain-
## 10

Project Documentation TemplateIT Department
based voting mechanisms have been proposed to enhance the transparency and verifiability of
electoral processes [4].  Taken together, these developments reflect a broader recognition that
blockchain’s core value proposition the ability to establish and preserve trust in a digital environ-
ment without requiring a central intermediary is applicable wherever the integrity, authenticity,
and accountability of records matter.
Of particular relevance to the present study is the growing application of blockchain within the
domain of digital identity management.  Conventional identity systems are typically character-
ized by centralized repositories of personal data, exposing individuals to risks of data breach,
unauthorized access, and loss of control over their own information.  Blockchain offers a com-
pelling alternative architecture in which identity credentials can be verified across a distributed
network without being stored in a single vulnerable location, thereby preserving both security
and individual privacy [3].  This capacity to support verifiable, user-controlled identity manage-
ment without reliance on any single authority positions blockchain as a foundational technology
for the system proposed in this study.
2.2.3smart contracts
Smart contracts are self-executing programs stored on a blockchain that automatically enforce
agreements when predetermined conditions are met [6]. The concept was first introduced by Nick
Szabo [7], who envisioned digital contracts that could be embedded in hardware and software
to make breaches expensive.  However, smart contracts only became practically implementable
with the emergence of ethereum, which provides a turing-complete programming environment
## [8]
In  essence,  smart  contracts  follow  ”if/when...then”  logic.   When  a  condition  is  satisfied,  the
contract  executes  the  corresponding  action  automatically  without  intermediaries  [9].   Once
deployed, the contract code is immutable and transparent, allowing anyone to audit its behavior.
For digital identity systems, smart contracts can function as identity registries.  They store cryp-
tographic hashes of user credentials and manage verification requests.  When a service provider
needs to verify identity, they query the smart contract, which validates digital signatures without
exposing sensitive user data [6].
## 11

Project Documentation TemplateIT Department
2.2.4cryptography in blockchain
Cryptography provides the mathematical foundation for blockchain security, ensuring data in-
tegrity, authentication, and non-repudiation [10].
2.2.4.1    hash functions
A hash function is A mathematical algorithm that maps input data of arbitrary size to A fixed
length output called A hash or digest [11].  Cryptographic hash functions have four essential
properties [12]:
Deterministic:  the same input always produces the same hash
Preimage resistance:  it is computationally infeasible to reverse A hash to find the original input
Avalanche effect:  a small change in input produces A significantly different hash
Collision resistance:  it is infeasible to find two different inputs that produce the same hash.
In blockchain, hash functions link blocks together; each block contains the hash of the previous
block,  creating an immutable chain [5].  Any modification to A block would change its hash,
breaking the chain and revealing tampering.
2.2.4.2    public-key cryptography
Public-key cryptography (asymmetric cryptography) uses A pair of mathematically related keys:
A private key kept secret by the owner, and A public key shared openly [11].  This solves the key
distribution problem inherent in symmetric cryptography,  where parties must share A secret
key beforehand [12].
In blockchain systems, the public key serves as A user’s address or identifier, while the private
key is used to authorize transactions and prove ownership [10].
## 12

Project Documentation TemplateIT Department
2.2.4.3    digital signatures
Digital signatures provide authenticity, integrity, and non-repudiation [12].
The process works as follows [10]:
The sender computes A hash of the message
The sender encrypts this hash using their private key this encrypted hash is the digital signature
The message and signature are sent to the recipient
The recipient decrypts the signature using the sender’s public key to obtain the hash
The recipient independently hashes the received message
If both hashes match, the signature is valid proving the message came from the sender and was
not altered.
Application  in  digital  identity:   when  a  user  proves  ownership  of  their  identity,  they  sign  a
challenge with their private key.  The verifier uses the user’s public key to validate this signature.
Since only the legitimate owner possesses the private key, successful verification authenticates
the user without revealing secrets [6].
2.2.5    Self-Sovereign Identity (SSI)
Self-sovereign identity (SSI) provides a decentralized approach where users maintain full owner-
ship and control over their personal data, eliminating dependence on centralized authorities.  In
traditional digital identity systems, personal data is stored in centralized databases managed by
institutions.  This approach shifts identity ownership to the individual.  Users can create, store,
and  manage  their  digital  credentials  independently.   Verification  is  supported  by  blockchain
platforms such as Ethereum, which provide a decentralized and immutable infrastructure.  The
SSI model typically includes three main roles:
-  Issuer:  an entity that issues verifiable credentials.
-  Holder:  the individual who stores and controls the credentials.
## 13

Project Documentation TemplateIT Department
-  Verifier:  an entity that validates the authenticity of the credentials.
Figure  2.3  shows  the  SSI  trust  triangle  and  the  interaction  between  the  issuer,  holder,  and
verifier.
Figure 2.3:  SSI trust triangle and participant interactions.
Verifiable credentials are digitally signed and can be cryptographically verified. According to the
W3C verifiable credentials data model [13], this mechanism allows selective disclosure, meaning
that only the required information is shared while the remaining data remains private.
M ̈uhle et al.  [14] explained that SSI enhances privacy, security, and user autonomy by combin-
ing decentralized identifiers with cryptographic verification.  Compared to centralized identity
systems,  SSI  reduces  reliance  on  intermediaries  and  enhances  user  privacy  and  control  over
personal data.
2.2.6    On-Chain and Off-Chain Storage Mechanisms
Blockchain-based  identity  systems  must  determine  how  identity  data  is  stored.   Blockchain
ledgers are immutable and transparent.  Once data is recorded, it cannot be modified.  While
this  improves  integrity,  it  may  raise  privacy  and  scalability  concerns  when  storing  sensitive
personal information.
Two main storage approaches are commonly used:
- On-chain storage
- Off-chain storage
## 14

Project Documentation TemplateIT Department
On-chain  storage  refers  to  recording  data  directly  on  the  blockchain  ledger,  where  public
blockchain networks ensure immutability and decentralized verification.  However, storing full
identity  data  on  a  blockchain  may  increase  transaction  costs,  reduce  system  scalability,  and
expose sensitive personal information.  For this reason, most self-sovereign identity (SSI) frame-
works avoid storing complete identity records directly on the blockchain, which is a decentralized
digital ledger [14].
Off-chain storage entails the preservation of identity data externally to the blockchain, with only
a cryptographic hash retained on-chain.  Verification procedures then confirm data integrity by
comparing the recomputed hash against the on-chain record.  This methodology is facilitated
by distributed storage solutions like InterPlanetary File System (IPFS), which offer secure and
content-addressable  storage  capabilities.   Consequently,  this  hybrid  model  augments  privacy,
mitigates blockchain expenses, and upholds trust through cryptographic validation [13].
## 2.3    Related Work
Blockchain-based digital identity management has been widely explored in recent years, driven
by  the  growing  need  for  more  secure  and  privacy-preserving  identity  solutions.   This  section
highlights some studies from 2019 to 2025 that discuss how decentralized identity systems are
designed, evaluated, and implemented, helping to better understand the challenges and possible
solutions in this field.
In 2019, El Haddouti and El Kettani did a side-by-side comparison of three well-known blockchain-
based identity management systems:  uPort, Sovrin, and ShoCard.  They used Cameron’s seven
laws of digital identity to rate each one.  They didn’t use a live prototype for their analysis;
instead,  they  used  system  documentation,  published  papers,  and  web  sources.   The  research
validated that all three platforms satisfy the directed identity requirement, while only Sovrin
and ShoCard satisfied user control and consent, and only uPort and Sovrin satisfied the require-
ment for minimal disclosure.  However, the work did not investigate the actual user experience,
creating a significant disparity between theoretical compliance and practical usability [15].
Two  years  later,  Garg  (2021)  [1]  proposed  a  decentralized  digital  identity  gateway  in  which
every individual is assigned a 16-digit Unique Digital Identification number linked to a multi-
## 15

Project Documentation TemplateIT Department
purpose digital ID card, eliminating the need for separate credentials across different services
and platforms. The system was built on Ethereum and IPFS for decentralized storage, combined
with asymmetric cryptography, distributed consensus algorithms, decentralized public key in-
frastructure, zero-knowledge proofs, and smart contracts to manage authentication, verification,
and third-party access without storing any personal data on the blockchain itself.  The author
demonstrated that such a framework could deliver meaningful gains in data portability, security,
and user autonomy enabling cross-border identity verification, preventing single points of fail-
ure, and allowing users to control exactly what information is shared and with whom through
a trust score mechanism enforced by smart contracts.  However,  the study remained entirely
conceptual  and  did  not  include  a  working  prototype  or  empirical  evaluation;  more  critically,
the author himself acknowledged that the system’s most fundamental obstacle is institutional
adoption, as the framework cannot function at scale without the active participation and ap-
proval of national governments and international organizations a dependency that no technical
solution alone can resolve.
Devi  et  al.   (2022)  built  a  blockchain-based  digital  identity  management  system  designed  to
give users full ownership and control over their personal credentials,  eliminating the reliance
on third-party intermediaries that characterizes traditional identity systems.  The system was
implemented using Ethereum smart contracts to store cryptographic hashes of user-submitted
documents, while the actual files were kept on IPFS for decentralized storage; users registered
and authenticated through MetaMask wallet addresses,  with dedicated modules provided for
uploading,  sharing,  viewing,  and tracking the transaction history of shared identities.  Smart
contracts  served  a  dual  role  not  only  recording  verification  events  as  timestamped  consent
proofs on the blockchain, but also automatically revoking a verifier’s access once the permitted
time  window  expired,  removing  the  need  for  any  manual  intervention  in  the  access  control
process.  The system successfully demonstrated that a self-sovereign, blockchain-backed identity
framework  could  be  built  and  made  functional  at  the  prototype  level;  however,  the  system
remains at the prototype stage, and the authors themselves note that mobile integration and
broader accessibility across age groups and nations are reserved for future work [16].
The research detailed in [17], released in 2023, proposed a decentralized digital identity system
driven by blockchain and Self-Sovereign Identity, built around a mobile identity wallet for both
Android and iOS that allows users to collect, store, and validate identification evidence with-
## 16

Project Documentation TemplateIT Department
out exposing any personal data to verifiers.  The system was implemented using Polygon ID
as the core identity platform, which leverages zero-knowledge proof cryptography through zk-
SNARKs to enable on-chain verifiable credentials while keeping all personal data stored locally
on the user’s device;  MetaMask handled wallet connectivity and token transfers, while React
JS powered the web application layer that connected the Holder, Issuer, and Verifier compo-
nents of the SSI ecosystem.  The authors demonstrated the system’s practical value through
an online voting use case, showing that blockchain-based SSI and ZKP together could deliver
secure voter identification, privacy-preserving authentication, and auditable election integrity
all without any central authority managing user credentials.  Despite these achievements, the
paper acknowledged, though largely implicitly, that scalability, widespread user adoption, and
the absence of a universal interoperability standard remain unresolved challenges that the pro-
totype  does  not  address,  and  the  system’s  modular  flexibility  while  presented  as  a  strength
also means that real-world deployment across different industries and regulatory environments
would require considerable additional work beyond what the study demonstrated.
Seyam and Habbal (2023) wrote a systematic review of blockchain-based identity management
solutions, focusing on platforms like ShoCard, uPort, DNS-IdM, and Health-ID. The study looks
at the architectures, components, and underlying technologies of these solutions and shows how
identity models have changed from centralized to decentralized and self-sovereign ones.  It also
looks at how blockchain makes security, privacy, and user control over personal data better.  The
authors also give a thorough review of identity services,  such as registration,  authentication,
and identity recovery systems.  The analysis shows that most solutions don’t have good identity
revocation  features,  but  some  systems,  like  uPort,  do  support  identity  recovery.   The  review
gives  a  clear  picture  of  how  blockchain-based  identity  management  works  right  now,  but  it
doesn’t  suggest  or  put  into  action  a  new  solution.   The  authors  also  point  out  that  there  is
still  a  lot  of  research  to  be  done  in  this  field,  especially  when  it  comes  to  identity  lifecycle
management.  Overall, this study is a useful resource for learning about current solutions and
finding important gaps that need more research [2].
Also  published  in  2023  [18],  Careja  and  Tapus  from  the  University  Politehnica  of  Bucharest
proposed and implemented a blockchain-based digital identity model in which trusted authorities
issue cryptographic proofs of authenticity for user attributes and store them on-chain, while all
actual  personal  data  remains  on  the  user’s  own  device  mirroring  the  way  public  institutions
## 17

Project Documentation TemplateIT Department
issue identity documents without holding custody of the individual’s private information.  The
system  was  built  on  the  Ethereum  blockchain  with  Solidity  smart  contracts  serving  as  the
on-chain  gateway  for  managing  signatures,  while  three  Python  APIs  one  for  users,  one  for
authorities,  and  one  for  verifiers  handled  signature  generation  and  verification  using  SHA-3
hashing  and  the  Elliptic  Curve  Digital  Signature  Algorithm  (ECDSA),  with  the  Web3  and
Ethereum Keys libraries bridging the application layer to the blockchain.  Evaluation through
a simulated university student platform demonstrated that the model could deliver a complete
and tamper-resistant identity service, with the SHA-3 and ECDSA schemes providing robust
security for which no known vulnerability exists.  However, the evaluation was carried out in
a controlled academic scenario with limited real-world participation, and the authors explicitly
acknowledged that Ethereum’s inherent inability to store large amounts of data represents a
significant structural constraint one that would need to be resolved by migrating the model to
a more storage capable blockchain before any broader deployment could be considered.
Moving into 2025 [19], Budhathoki et al.  proposed IVBlock, a hybrid lockchain-based identity
verification  system  designed  to  balance  decentralization  with  practical  performance.   Rather
than storing sensitive personal data on-chain, the system keeps identity information off-chain
while recording only cryptographic proofs on the blockchain reducing network strain and pre-
serving user privacy.  Smart contracts built in Solidity automate the verification process using
Zero-Knowledge Proofs, eliminating reliance on any central authority for authentication deci-
sions.  Testing carried out on a local Ganache blockchain simulator showed transaction latency
of 1.2 seconds with up to 20 users,  rising to 2.3 seconds at 50 users acceptable performance,
though  the  simulated  environment  limits  how  confidently  these  figures  can  be  generalized  to
large-scale real-world deployment.  The authors identified scalability under heavier loads, depen-
dence on centralized parties for initial registration, and regulatory compliance with frameworks
such as GDPR as challenges that remain open for future work.
Reference [20],  also from 2025,  proposed a comprehensive blockchain-based identity manage-
ment framework in which users generate cryptographic key pairs to create decentralized identi-
fiers, trusted authorities issue digitally signed verifiable credentials stored on-chain, and smart
contracts  automate  the  entire  verification  and  access  control  pipeline  without  involving  any
central intermediary.  The architecture was built around Ethereum-compatible blockchain in-
frastructure, W3C DID and VC standards, zero-knowledge proofs for selective disclosure, and a
## 18

Project Documentation TemplateIT Department
structured five-stage implementation procedure covering registration, verification, authentica-
tion, secure storage, and deployment with integration into sectors such as banking, healthcare,
and government services.  The study demonstrated that combining DIDs, verifiable credentials,
smart contracts, and cryptographic privacy techniques into a single cohesive framework could
deliver tamper-proof authentication, user data sovereignty, and cross-platform interoperability
establishing a theoretically sound and standards-compliant foundation for next-generation iden-
tity management.  However, the work remained largely conceptual and design-oriented rather
than a tested deployment; the authors themselves acknowledged that scalability hurdles, regu-
latory compliance complexities, user adoption friction, and cross-blockchain interoperability are
all challenges that the proposed framework does not yet resolve, leaving its real-world feasibility
contingent on future technical and institutional developments.
Velmurugan et al.  (2025) [21] proposed a hybrid blockchain-based digital identity management
framework designed to tackle the security, scalability, and energy inefficiency shortcomings of
existing centralized and traditional blockchain identity systems simultaneously something few
prior works had attempted within a single unified architecture.  The framework was built on
Hyperledger  Fabric  using  a  hybrid  model  that  combined  public  and  private  blockchain  lay-
ers,  with  SHA-256  cryptographic  hashing  and  Elliptic  Curve  Cryptography  securing  identity
data at rest, smart contracts automating registration and verification, a novel token-based se-
lective disclosure mechanism enabling users to share only the identity attributes required for a
given interaction, Zero-Knowledge Proofs preserving privacy during verification, and a combined
Proof of Authority and Practical Byzantine Fault Tolerance consensus mechanism replacing the
energy-intensive Proof of Work approach; sharding was also applied to partition the ledger and
sustain  performance  under  high  transaction  loads.   Simulation  results  on  a  50-node  network
demonstrated that the framework achieved approximately 950 transactions per second, reduced
latency by 40%, increased throughput by 30%, cut energy consumption by 50% compared to
Ethereum, and delivered a 45% reduction in unauthorized access attempts collectively estab-
lishing it as one of the more performance-oriented identity frameworks in the literature.  Despite
these impressive figures, the authors acknowledged that initial deployment complexity and the
integration of multiple advanced cryptographic technologies into a coherent production system
require further exploration, and that quantum-resistant cryptography and standardized global
interoperability remain future work meaning the framework, as evaluated, exists in a simulated
## 19

Project Documentation TemplateIT Department
environment rather than a real-world deployment.
Finally, published in 2025 [22], Gurav et al.  developed a blockchain-based digital identity ver-
ification  system  delivered  as  an  Android  application,  designed  to  give  users  full  control  over
their decentralized identifiers while enabling secure, QR-code-based credential sharing without
relying  on  any  central  authority.   The  system  was  built  on  Ethereum  and  Solidity  for  smart
contract execution, with MetaMask handling blockchain wallet integration, Web3j bridging the
Android app to the blockchain network, the Android Biometric API enabling biometric authen-
tication, Google ML Kit providing OCR capabilities, and IPFS alongside Firebase serving as
off-chain storage for identity data.  The prototype successfully demonstrated the feasibility of
mobile-native blockchain identity verification, combining DID generation, verifiable credentials,
QR-based identity sharing, and self-sovereign identity principles into a single Android applica-
tion that proved functional and tamper-resistant in testing.  However, the Admin and Service
module  responsible  for  scanning  and  retrieving  identity  information  for  trustless  third-party
verification was not implemented, scalability and cross-platform interoperability remained only
partially addressed, and the authors acknowledged that user adoption strategies and integration
with legacy systems and regulatory frameworks are challenges that require considerably more
work before the system could be deployed at real-world scale.
In summary, the studies reviewed in this chapter collectively examine the application of blockchain
technology to digital identity management from a broad range of perspectives, spanning com-
parative  analyses,  prototype  implementations,  systematic  reviews,  and  performance-oriented
frameworks.   Comparative  works  evaluated  existing  blockchain  identity  platforms  against  es-
tablished identity principles, while systematic reviews mapped the evolution of identity models
from centralized architectures toward self-sovereign ones, revealing persistent gaps in revocation
mechanisms and identity lifecycle management.  Implementation-focused studies proposed and
built functional decentralized identity systems using combinations of Ethereum,  IPFS, smart
contracts,  zero-knowledge  proofs,  and  SSI  frameworks,  each  demonstrating  meaningful  gains
in  user  privacy,  data  ownership,  and  authentication  security.   More  recent  works  extended
the  field  toward  performance  efficiency  and  mobile  accessibility,  achieving  notable  improve-
ments in throughput, latency, and energy consumption.  Taken together, these studies confirm
that blockchain technology offers a sound and increasingly mature foundation for secure, user-
controlled identity management, and that the integration of decentralized identifiers, verifiable
## 20

Project Documentation TemplateIT Department
credentials, and cryptographic privacy techniques represents the most promising direction for
addressing the limitations that centralized systems have long left unresolved.
## 2.4    Proposed System
The  proposed  system  overcomes  limitations  in previous  work  using  cryptographic  techniques
and decentralized infrastructure.  SHA-256 hashes convert identity documents into fixed-length
cryptographic representations, ensuring raw data is never exposed on-chain and any unautho-
rized changes are easily detectable.  Public-key cryptography generates a unique key pair for
each user, enabling secure authentication without a central authority, while digital signatures
verify identity during interactions without revealing private information.  Smart contracts on
the Ethereum blockchain manage access control, allowing users to grant or revoke verifier per-
missions on-chain and selectively disclose only relevant credentials.  Figure 2.4 illustrates the
privacy mechanisms of the proposed system.
Figure 2.4:  Privacy Mechanisms of the Proposed System.
In addition to these security features, the system will also feature a carefully designed UI/UX
to ensure accessibility for all users, regardless of technical background.
## 21

Project Documentation TemplateIT Department
## 2.5    Summary
Chapter Two has established the conceptual and technical foundation upon which the proposed
system  is  built.   The  background  section  introduced  the  core  technologies  the  system  relies
upon,  beginning  with  the  structural  limitations  of  traditional  digital  identity  systems,  then
progressing through blockchain technology, smart contracts, cryptographic techniques encom-
passing hash functions, public-key cryptography and digital signatures, Self-Sovereign Identity
as the governing model for user-centric control, and on-chain and off-chain storage mechanisms
as the architectural approach for balancing integrity with privacy.  The related work section re-
viewed ten studies spanning 2019 to 2025, covering comparative evaluations, systematic reviews,
functional prototypes, and performance-oriented frameworks, each contributing to a clearer un-
derstanding of what has been achieved and what gaps remain open in the field.  The proposed
system section then introduced how the project addresses those gaps by combining SHA-256
hashing, public-key cryptography, digital signatures, and Ethereum smart contracts into a cohe-
sive architecture that ensures user privacy, selective disclosure, and decentralized access control.
Taken together, the sections of this chapter confirm that the proposed system is grounded in
a well-established body of research and targets a genuine and still unresolved problem in the
design of secure, user-controlled digital identity management.
## 22

## Chapter 3
## METHODOLOGY
## 23

Project Documentation TemplateIT Department
## METHODOLOGY
## 3.1    Introduction
This chapter presents the practical design of the proposed decentralized digital identity man-
agement system following the discussion of the theoretical aspects in the previous chapter.  The
objective of this chapter is to illustrate how to convert the theoretical concepts into a functional
system.  It describes the Software Development Life Cycle SDLC methodology and its phases,
the system architecture, and process modeling using diagrams such as Use Case and Sequence
Diagrams.   It  also  describes  the  security  features  implemented  to  ensure  data  integrity  and
privacy.
## 3.2    Methodology Approach
Developing an information system requires a clear and organized methodology to ensure that
all stages of the system are properly planned and executed.  In this project, a structured devel-
opment approach is followed to guide the creation of the proposed blockchain-based personal
digital identity management system.
To achieve this, the SDLC is adopted as a guiding framework.  This approach helps in organizing
the development process into logical stages, making it easier to manage system requirements,
design  components,  and  implementation  activities.   It  also  supports  better  decision-making
throughout the project by providing a clear view of the system’s progress and structure.
The  selected  methodology  enables  the  development  of  a  secure  and  decentralized  system  by
ensuring that each stage contributes to building a reliable solution that meets both technical
and user requirements.
3.2.1    Type of Selected Method
The SDLC approach divides the system development process into a set of interconnected phases.
Each phase focuses on a specific aspect of the system, and together they ensure the successful
## 24

Project Documentation TemplateIT Department
development of the proposed solution.
-  Planning: The development process begins with identifying the problem and defining the
purpose of the system.  In this project, the need for a secure and user-controlled identity
management system is recognized.  The limitations of traditional centralized systems are
reviewed, and the main goals of the proposed system are established.  These goals include
improving data privacy, enhancing security, and allowing users to control their own identity
information.
-  Analysis: During this phase, the system requirements are defined, focusing on identifying
both Functional and Non-Functional Requirements.
## •  Functional Requirements:
-  User Registration: The system shall allow users to register by connecting their
blockchain wallet (MetaMask).
-  Wallet  Authentication:  The  system  shall  authenticate  users  by  requesting
a  digital  signature  of  a  unique  nonce  via  their  blockchain  wallet  (MetaMask).
Authentication shall succeed only if the signature is cryptographically verified
against the registered wallet address.
-  Document Upload and Storage:  The system shall allow authenticated users
to upload identity documents.  The documents shall be stored on IPFS as off-
chain storage, and only their cryptographic hash and storage reference shall be
recorded  on  the  blockchain.   No  personal  data  shall  be  stored  directly  on  the
blockchain.
-  Credential Issuance:  The system shall allow authorized issuers to issue digi-
tally signed credentials to registered users.  The issued credential shall be stored
on  IPFS,  and  its  cryptographic  hash  shall  be  anchored  on  the  blockchain  to
ensure its authenticity and integrity.
-  Credential  Management:   The  system  shall  provide  users  with  a  personal
dashboard to view all credentials associated with their account.  The dashboard
shall  display  each  credential’s  type,  issuer,  issuance  date,  and  current  status
(active or revoked).
## 25

Project Documentation TemplateIT Department
-  Grant Access Control: The system shall allow users to grant a specific verifier
time-limited access to view their credentials.  The user shall specify the verifier
and  the  duration  of  access.   The  access  permission  shall  be  recorded  on  the
blockchain.
-  Revoke Access Control:  The system shall allow users to revoke a previously
granted access permission at any time.  Upon revocation, the verifier shall im-
mediately lose the ability to access the user’s credentials.  The revocation shall
be recorded on the blockchain.
-  Identity Verification:  The system shall allow authorized verifiers to verify a
user’s identity.  The system shall confirm that the verifier holds a valid access
permission,  retrieve the credential from storage,  and compare its hash against
the value recorded on the blockchain.  The verifier shall receive only a verification
result (Verified or Not Verified) without access to the full identity document.
-  Data Integrity Verification:  The system shall verify the integrity of identity
documents during verification by recomputing their hash and comparing it  to
the value stored on the blockchain.  If a mismatch is detected, the verification
request shall be rejected and the user shall be notified.
-  Transaction Recording:  The system shall record all identity-related opera-
tions including registration,  credential issuance,  access grant,  and access revo-
cation  as  immutable  entries  on  the  blockchain.   Each  record  shall  include  the
actor’s address, the operation type, and a timestamp.
-  Issuer  Authorization:   The  system  shall  maintain  a  registry  of  authorized
issuers.   Only  registered  issuers  shall  be  permitted  to  issue  credentials.   Any
credential  issuance  attempt  from  an  unregistered  address  shall  be  rejected  by
the system.
-  Audit  Log:  The  system  shall  provide  users  with  a  read-only  activity  log  on
their dashboard, displaying all blockchain events associated with their account,
including registration, credential issuance, access grants, revocations, and verifi-
cation attempts.
-  Error Notifications:  The system shall display clear and informative messages
to users when an operation fails, including wallet connection errors, upload fail-
ures, transaction rejections, and expired access permissions. Error messages shall
## 26

Project Documentation TemplateIT Department
be written in plain language without exposing technical system details.
-  Non-Functional Requirements:
-  Security:  The system shall protect all identity data using cryptographic tech-
niques.  Identity documents shall be hashed using SHA-256 before storage.  All
transactions shall be digitally signed by the user’s blockchain wallet.  The system
shall ensure that only the identity owner can control access to their credential.
-  Privacy:  The  system  shall  ensure  that  no  personally  identifiable  information
is  stored  on  the  blockchain.   All  identity  documents  shall  be  kept  in  off-chain
storage, with only their cryptographic hashes recorded on-chain.  Verifiers shall
receive  only  a  verification  result  and  shall  not  have  access  to  the  full  identity
document unless explicitly permitted by the user.
-  Performance:  The system shall respond to user actions in a timely manner.
The  user  interface  shall  load  within  a  reasonable  time  under  normal  network
conditions.  Blockchain transaction confirmation is dependent on the Ethereum
network  and  is  expected  to  complete  within  the  standard  block  confirmation
time.
-  Scalability: The system shall be designed to accommodate a growing number of
registered users and transactions without significant degradation in performance.
The architecture shall separate on-chain and off-chain components to minimize
blockchain storage costs as usage increases.
-  Usability:  The system shall provide a simple and intuitive web-based interface
that can be used by individuals without prior blockchain experience.  All main
operations shall be clearly accessible from the user dashboard, and the system
shall display descriptive status messages for all ongoing and completed actions.
-  Reliability:  The system shall operate consistently and handle errors gracefully.
If an external service such as IPFS becomes temporarily unavailable, the system
shall notify the user and prevent incomplete operations from being recorded on
the blockchain.
-  Availability:  The system shall be available to users during normal operating
hours.  The frontend application shall aim for high availability, and any planned
maintenance shall be minimised.  The system shall inform users when external
## 27

Project Documentation TemplateIT Department
dependencies such as the blockchain network are unavailable.
-  Maintainability:  The  system  shall  be  developed  using  a  modular  and  well-
documented  codebase  to  facilitate  future  updates  and  improvements.   Smart
contract functions shall be clearly documented, and the frontend shall be struc-
tured to allow independent modification of its components.
-  Design:   In  the  design  phase,  the  structure  of  the  system  is  defined.   The  system  is
organized  as  a  decentralized  model  that  combines  blockchain  technology  with  external
storage.  Key components such as smart contracts, user wallets, frontend interface, and
IPFS  storage  are  specified.   In  addition,  system  diagrams  are  created  to  represent  how
different parts of the system interact with each other.
-  Implementation:  At this stage, the system will be built using the selected technologies.
Smart contracts will be developed to handle identity-related operations on the blockchain.
The user interface will be implemented to allow interaction with the system, and wallet
integration will be used for authentication and transaction signing.  Data storage will be
handled using IPFS to ensure security and decentralization.
-  Testing:  Once  the  system  is  developed,  it  will  be  tested  to  verify  that  it  performs  as
expected.  Different operations within the system will be evaluated to ensure correctness
and  reliability.   The  system  will  also  be  checked  for  possible  errors  or  weaknesses,  and
necessary improvements will be made to enhance performance and security.
-  Maintenance:  After the system is completed, ongoing support will be required to main-
tain its performance.  This will include fixing any issues that arise, updating system fea-
tures, and improving functionality over time.  Additional enhancements will be introduced
based on future requirements.
## 28

Project Documentation TemplateIT Department
## 3.3    System Architecture
## Figure 3.1:  System Architecture
As shown in Figure 3.1, the system involves three main actors:  the Issuer, the Holder/User, and
the Verifier, all interacting through the frontend application.  The frontend is the primary inter-
face that allows users to upload identity documents and initiate operations.  Every transaction
is authenticated via MetaMask signature.  Identity documents are uploaded from the frontend
to IPFS for off-chain storage.  IPFS returns a Content Identifier (CID) to the frontend, which
is included in a signed transaction and submitted to the smart contract.  The smart contract
stores the document hash and CID on the Ethereum blockchain, ensuring data integrity and
immutability while sensitive data remains off-chain.
## 3.4    System Design
This  section  presents  the  architectural  design  of  the  proposed  system,  including  its  use  case
diagram, sequence diagrams for each workflow, and the security mechanisms applied to ensure
integrity, authenticity, and access control.
## 29

Project Documentation TemplateIT Department
## 3.4.1    Use Case Diagram
Our system includes three main actors:  the Holder/User, the Issuer, and the Verifier, each with
specific use cases that define their interactions with the system. The Holder/User can register an
identity, which involves submitting documents and storing them on IPFS, requesting credentials,
granting access to verifiers, and revoking access.  The Issuer is responsible for issuing credentials,
including signing and uploading them to IPFS. The Verifier can request verification and verify
the Holder’s identity.  These use cases are shown in Figure 3.2.
## Figure 3.2:  Use Case Diagram
## 3.4.2    Sequence Diagram
A sequence diagram illustrates the interactions between system participants (actors and com-
ponents)  for  a  given  scenario.   The  following  diagrams  cover  the  five  main  workflows  of  the
Blockchain-Based  Personal  Digital  Identity  Management  System.   Each  diagram  shares  the
same  set  of  participants:  Issuer  Service/Backend,  User,  User  Wallet  (MetaMask),  Frontend,
Smart Contract, IPFS, and Verifier.
## 30

Project Documentation TemplateIT Department
## •  User Registration Workflow
Figure 3.3:  Flow A User Registration (Self-Issued).
This workflow covers the process by which a user registers their identity on the system.
The user connects their MetaMask wallet to the frontend, which retrieves their Ethereum
wallet address.  The user then submits their identity documents; the frontend computes a
SHA-256 hash, uploads the documents to IPFS, and requests a signed transaction from
the user’s wallet.  The signed transaction is sent to the smart contract, which verifies the
sender’s address and stores the hash and CID on-chain.  Upon successful on-chain storage,
the frontend notifies the user of successful registration, as shown in Figure 3.3.
## •  Credential Issuance Workflow
## Figure 3.4:  Flow B Credential Issuance
This workflow describes how a trusted Issuer creates and anchors a Verifiable Credential
on behalf of a user.  The Issuer generates the credential, signs it using the Issuer Private
## 31

Project Documentation TemplateIT Department
Key, uploads an encrypted copy to IPFS, stores the SHA-256 hash of the credential on
the Ethereum smart contract, and finally delivers the signed credential together with its
IPFS Content Identifier (CID) to the user.  The on-chain hash serves as a tamper-evident
anchor:  any future verification attempt will recompute and compare against this stored
value, as shown in Figure 3.4.
## •  Access Granting Workflow
## Figure 3.5:  Flow C Grant Verifier Access
This workflow allows a user to grant a specific verifier time-limited access to their identity
record.  The user selects the verifier address and sets an expiry time through the frontend.
The  frontend  constructs  an  access-grant  transaction  and  asks  the  user’s  wallet  to  sign
it.  The signed transaction is submitted to the smart contract, which verifies the sender
and logs the access grant with its expiry timestamp.  The frontend then notifies the user
that access has been successfully granted.  This mechanism implements the principle of
selective, time-bounded disclosure, as shown in Figure 3.5.
## 32

Project Documentation TemplateIT Department
## •  Identity Verification Workflow
## Figure 3.6:  Flow D Identity Verification
This  read-only  workflow  begins  when  the  verifier  requests  identity  verification  through
the frontend.  The frontend calls the smart contract’s verifyIdentity(userAddr) function.
The smart contract checks that the verifier holds a valid access permission, retrieves the
document from IPFS using the stored CID, recomputes its SHA-256 hash, and compares
it with the on-chain hash.  If the identity is issuer-issued, the smart contract additionally
verifies the issuer’s digital signature.  For self-issued identities,  only hash comparison is
performed.  The result (Verified/Rejected) is returned to the frontend and displayed to
the verifier, as shown in Figure 3.6.
## •  Access Revocation Workflow
## Figure 3.7:  Flow E Revoke Verifier Access
## 33

Project Documentation TemplateIT Department
This workflow enables a user to withdraw access from a previously authorized verifier at
any time, reinforcing user sovereignty.  The user selects the verifier to revoke through the
frontend, which requests a wallet signature.  After the user signs with their private key, a
revokeAccess(verifier) transaction is sent to the smart contract.  The contract verifies the
sender’s identity, updates the access record to mark the verifier as revoked, and returns a
transaction receipt.  The frontend then notifies the user that access has been successfully
revoked.  This workflow ensures that users retain perpetual control over who may access
their identity data, as shown in Figure 3.7.
## 3.4.3    Applied Security Mechanisms
The  security  of  the  proposed  system  builds  upon  the  cryptographic  primitives  introduced  in
Section 2.2.4 of Chapter 2. While that section provided the theoretical background, the following
subsections describe their specific application within our architecture, demonstrating how they
collectively enforce integrity, authenticity, and non-repudiation.
3.4.3.1    Application of Hashing in Credential Integrity
Within the proposed system, SHA-256 is applied at two critical stages. First, during registration,
the user’s identity document is hashed before storage on IPFS, and the resulting fixed-length
digest is anchored on the blockchain via the smart contract.  Any subsequent modification to
the original document would produce a different hash, rendering the on-chain reference invalid
and detectable.  Second, during verification, the verifier recomputes the hash of the presented
credential and compares it with the on-chain hash.  A match confirms that the credential has not
been altered since issuance.  As established in Section 2.2.4.1, the one way property of SHA-256
ensures that the original document cannot be reconstructed from its hash, preserving on-chain
privacy.
3.4.3.2    Application of Digital Signatures in Credential Authenticity
Digital signatures ensure that only authorized and registered issuers can produce valid creden-
tials.  Upon issuance, the issuer signs the credential hash with their private key.  This signature
## 34

Project Documentation TemplateIT Department
is  embedded  in  the  verifiable  credential  and  recorded  on  the  blockchain  (as  detailed  in  Sec-
tion 2.2.4.3).  During verification, the smart contract retrieves the issuer’s public key from the
blockchain registry and verifies the signature.  A valid signature proves two properties simul-
taneously:  the credential was produced by the legitimate issuer, and its content has not been
modified after signing.  This mechanism directly addresses credential forgery and impersonation.
3.4.3.3    Access Control via Smart Contract
Access control is enforced entirely through the smart contract without relying on any central
authority.   The  identity  owner  can  authorize  a  specific  verifier  to  access  their  credentials,  or
immediately  withdraw  that  permission  at  any  time  when  needed.   Every  authorization  and
revocation decision is permanently recorded on the Ethereum ledger, producing a transparent
and tamper-proof audit trail of all access decisions made throughout the credential lifecycle.
## 3.4.3.4    Selective Disclosure
When a verifier requests identity verification,  the smart contract validates the cryptographic
signature and confirms that the presented hash matches the on-chain record without retrieving
or exposing the full identity document stored on IPFS. The verifier receives only a confirmation
of credential validity, and no identity attribute can be accessed unless the identity owner has
explicitly granted permission on-chain.
## 3.5    Summary
This chapter presented the design of the proposed blockchain based digital identity management
system, building directly on the theoretical foundation from Chapter 2.  The system architecture
was described, showing the interaction between the Issuer, Holder, and Verifier using Ethereum
smart contracts, IPFS, and MetaMask, the system behaviour was modelled using a Use Case
Diagram and five Sequence Diagrams that cover registration, issuance, access granting, verifi-
cation, and revocation.  Finally, the core security mechanisms were outlined:  hashing for data
integrity, digital signatures for authenticity, smart contract based access control, and selective
## 35

Project Documentation TemplateIT Department
disclosure  of  credentials.   Together,  these  design  elements  provide  a  secure  and  decentralised
blueprint ready for implementation.
## 36

## Appendix A
## Project Installation
## 37

## References
[1]  R. Garg, “Blockchain based identity solutions,” International Journal of Computer Science
& Information Technology, vol. 13, no. 4, Aug. 2021.
[2]  H. Seyam and A. Habbal, “A systematic review of blockchain-based identity management
solutions,” 2023.
[3]  C. Di Ciccio, “Blockchain and distributed ledger technologies,” in The Role of Distributed
Ledger  Technology  in  Banking:  From  Theory  to  Practice, S. Leo and I. C. Panetta, Eds.
Cambridge, UK: Cambridge University Press, 2023, pp. 11–34.
[4]  I. Abrar and J. A. Sheikh, “Current trends of blockchain technology:  Architecture, appli-
cations, challenges, and opportunities,” Discover Internet of Things, vol. 4, no. 7, 2024.
[5]  S. Nakamoto, “Bitcoin:  A peer-to-peer electronic cash system,” Oct. 2008.
[6]  A. M. Antonopoulos and G. Wood,  Mastering  Ethereum:  Building  Smart  Contracts  and
DApps.    Sebastopol, CA, USA: O’Reilly Media, 2018.
[7]  N.  Szabo,  “Formalizing  and  securing  relationships  on  public  networks,”  First  Monday,
vol. 2, no. 9, 1997.
[8]  V. Buterin,  “Ethereum:  A next-generation smart contract and decentralized application
platform,” 2014, white Paper.
[9]  K. Christidis and M. Devetsikiotis, “Blockchains and smart contracts for the internet of
things,” IEEE Access, vol. 4, pp. 2292–2303, 2016.
[10]  A. Narayanan, J. Bonneau, E. Felten, A. Miller, and S. Goldfeder, Bitcoin and Cryptocur-
rency Technologies.    Princeton, NJ, USA: Princeton University Press, 2016.
## 38

Project Documentation TemplateIT Department
[11]  C. Paar and J. Pelzl,  Understanding  Cryptography:  A  Textbook  for  Students  and  Practi-
tioners.    Berlin, Germany:  Springer, 2009.
[12]  A. J. Menezes, P. C. van Oorschot, and S. A. Vanstone, Handbook of Applied Cryptography.
Boca Raton, FL, USA: CRC Press, 1996.
[13]  World   Wide   Web   Consortium   (W3C),   “Verifiable   credentials   data   model   1.1,”
W3C   Recommendation,   Mar.   2022.   [Online].   Available:https://www.w3.org/TR/
vc-data-model/
[14]  A. M ̈uhle, A. Gr ̈uner, T. Gayvoronskaya, and C. Meinel, “A survey on essential components
of a self-sovereign identity,” Computer Science Review, vol. 30, pp. 80–86, Nov. 2018.
[15]  S.  El  Haddouti  and  M.  D.  E.-C.  El  Kettani,  “Analysis  of  identity  management  systems
using  blockchain  technology,”  in  Proc.  Int.  Conf.  on  Networking  and  Advanced  Systems
(COMMNET), Rabat, Morocco, 2019, pp. 1–7.
[16]  S. Devi, S. Kotian, M. Kumavat, and D. Patel, “Digital identity management system using
blockchain,” SSRN Electronic Journal, Apr. 2022.
[17]  A. R. Raipurekar, S. Bobde, A. Tripathi, and M. Sharma, “Digital identity system using
blockchain-based  self-sovereign  identity,”  in  Proc.  21st  OITS  Int.  Conf.  on  Information
Technology (OCIT).    IEEE, 2023.
[18]  A.-C. Careja and N. Tapus, “Digital identity using blockchain technology,” in Proc.  10th
Int. Conf. on Information Technology and Quantitative Management (ITQM), ser. Procedia
Computer Science, vol. 221, 2023, pp. 1074–1082.
[19]  P. Budhathoki, G. Upreti, M. Giri, A. Yadav, and S. Noor, “IVBlock:  A blockchain-based
digital  identity  verification  system,”  in  Proc.  IEEE  SoutheastCon,  Concord,  NC,  USA,
2025, pp. 631–636.
[20]  S.  Gobika  and  N.  Vaishnavi,  “Blockchain  based  identity  management  system,”  Interna-
tional  Journal  of  Scientific  Research  in  Computer  Science,  Engineering  and  Information
Technology, vol. 11, no. 2, pp. 1413–1420, Mar.–Apr. 2025.
[21]  M. Velmurugan, C. K. Shinzer, G. Maya, R. Ramya, R. Kanimozi, and Syed Ismail Abdul
Latiff,  “A  hybrid  blockchain  framework  for  secure,  scalable,  and  energy-efficient  digital
## 39

Project Documentation TemplateIT Department
identity management with token-based selective disclosure,” in  Proc.  2025  Int.  Conf.  on
Electronics and Renewable Systems (ICEARS), 2025.
[22]  D. S. Gurav, S. R. Gurav, A. S. Mate, M. M. Kumbhar, and V. B. Mohite, “Digital identity
verification:   A  blockchain-based  system  for  verifying  and  managing  digital  identities,”
International  Journal  of  Progressive  Research  in  Engineering  Management  and  Science
(IJPREMS), vol. 5, no. 4, pp. 1748–1752, Apr. 2025.
## 40