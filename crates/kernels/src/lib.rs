//! Synthetic acceptance fixture for governance checks.

/// Returns the fixed fixture value.
pub fn fixture() -> u8 {
    1
}

#[cfg(test)]
mod tests {
    #[test]
    fn fixed_fixture_value() {
        assert_eq!(super::fixture(), 1);
    }
}
