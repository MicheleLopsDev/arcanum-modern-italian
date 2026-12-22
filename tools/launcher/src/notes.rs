//! Convert published Markdown to plain UTF-8 plus display ranges. The SDL
//! renderer never interprets HTML, downloads images or executes link targets.
use crate::update::Release;
use pulldown_cmark::{Event, Options, Parser, Tag, TagEnd};
use std::fmt::Write;

// Keep in sync with NoteStyle in the SDL renderer.
const STRONG: u8 = 1;
const ITALIC: u8 = 2;
const HEADING: u8 = 4;
const CODE: u8 = 8;
const LINK: u8 = 16;
const STRIKE: u8 = 32;
const VERSION: u8 = 64;

#[derive(Default, Debug, PartialEq)]
pub struct Notes {
    pub text: String,
    // Optional header extension. Offsets refer to UTF-8 bytes in the last
    // field, so older renderers can still display the plain text.
    pub styles: String,
}

impl Notes {
    fn push(&mut self, value: &str, style: u8) {
        let start = self.text.len();
        self.text.extend(
            value
                .chars()
                .filter(|c| !c.is_control() || *c == '\n' || *c == '\t'),
        );
        let end = start + self.text[start..].trim_end_matches('\n').len();
        if style != 0 && end > start && self.styles.len() < 256 * 1024 {
            if self.styles.is_empty() {
                self.styles.push_str("|md1:");
            }
            write!(self.styles, "{start},{end},{style};").unwrap();
        }
    }

    fn line(&mut self) {
        if !self.text.is_empty() && !self.text.ends_with('\n') {
            self.text.push('\n');
        }
    }

    fn markdown(&mut self, raw: &str) {
        let mut style = 0;
        let mut stack = Vec::new();
        let mut lists = Vec::new();
        let mut link = None;
        let mut paragraph = false;
        let options = Options::ENABLE_STRIKETHROUGH | Options::ENABLE_TASKLISTS;
        for event in Parser::new_ext(raw, options) {
            if paragraph && !matches!(event, Event::End(_)) {
                if lists.is_empty() && !self.text.ends_with("\n\n") {
                    self.text.push('\n');
                }
                paragraph = false;
            }
            match event {
                Event::Start(tag) => {
                    stack.push(style);
                    match tag {
                        Tag::Heading { .. } => style |= HEADING | STRONG,
                        Tag::Strong => style |= STRONG,
                        Tag::Emphasis | Tag::BlockQuote(_) => style |= ITALIC,
                        Tag::Strikethrough => style |= STRIKE,
                        Tag::CodeBlock(_) => style |= CODE,
                        Tag::List(start) => {
                            self.line();
                            lists.push(start);
                        }
                        Tag::Item => {
                            self.line();
                            self.text
                                .push_str(&"   ".repeat(lists.len().saturating_sub(1).min(8)));
                            if let Some(Some(n)) = lists.last_mut() {
                                self.push(&format!("{n}. "), STRONG);
                                *n = n.saturating_add(1);
                            } else {
                                self.push("• ", STRONG);
                            }
                        }
                        Tag::Link { dest_url, .. } => {
                            link = Some((self.text.len(), dest_url));
                            style |= LINK;
                        }
                        _ => {}
                    }
                }
                Event::End(tag) => {
                    style = stack.pop().unwrap_or_default();
                    match tag {
                        TagEnd::Link => {
                            if let Some((start, url)) = link.take() {
                                if !url.is_empty() && &self.text[start..] != url.as_ref() {
                                    self.push(&format!(" ({url})"), LINK);
                                }
                            }
                        }
                        TagEnd::List(_) => {
                            lists.pop();
                            paragraph = true;
                        }
                        TagEnd::Item => self.line(),
                        TagEnd::Paragraph | TagEnd::CodeBlock | TagEnd::Heading(_) => {
                            self.line();
                            paragraph = true;
                        }
                        _ => {}
                    }
                }
                Event::Text(s) => self.push(&s, style),
                Event::Code(s) => self.push(&s, style | CODE),
                Event::SoftBreak | Event::HardBreak => self.text.push('\n'),
                Event::Rule => self.push("————————————————\n", VERSION),
                Event::TaskListMarker(done) => self.push(if done { "[x] " } else { "[ ] " }, CODE),
                _ => {}
            }
        }
        // Remove the synthetic paragraph terminator, keeping code ranges valid.
        if self.text.ends_with('\n') {
            self.text.pop();
        }
    }
}

pub fn release_text(raw: &str) -> Notes {
    let mut notes = Notes::default();
    notes.markdown(raw);
    notes
}

pub fn history_text(items: &[Release]) -> Notes {
    let mut notes = Notes::default();
    for item in items {
        if !notes.text.is_empty() {
            notes.text.push_str("\n\n");
        }
        notes.push(&item.tag_name, VERSION | STRONG);
        let body = item.body.trim();
        if body.is_empty() {
            continue;
        }
        let compact = !body.contains('\n') && body.chars().count() <= 80 && !body.starts_with('#');
        notes.text.push_str(if compact { " · " } else { "\n" });
        notes.markdown(body);
    }
    notes
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn inline_styles_are_utf8_byte_ranges() {
        let n = release_text("## Élan\n\n- **A *B*** and `C`\n- ~~old~~");
        assert_eq!(n.text, "Élan\n\n• A B and C\n• old");
        assert_eq!(
            n.styles,
            "|md1:0,5,5;7,11,1;11,13,1;13,14,3;19,20,8;21,25,1;25,28,32;"
        );
    }

    #[test]
    fn lists_links_and_code_are_inert() {
        let n =
            release_text("3. [Link](https://example.org)\r\n4. **Next**\n\n```\n**literal**\n```");
        assert_eq!(
            n.text,
            "3. Link (https://example.org)\n4. Next\n\n**literal**"
        );
        assert!(!n.styles.contains(['\n', '\t']));
        assert_eq!(
            release_text("<https://example.org>").text,
            "https://example.org"
        );
        assert_eq!(release_text("![alt](remote.png)").text, "alt");
    }
}
