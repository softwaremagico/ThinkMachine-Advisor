/*
 *  Copyright (C) 2026 Softwaremagico
 *
 *  This software is designed by Jorge Hortelano Otero. Jorge Hortelano Otero  <softwaremagico@gmail.com> Valencia (Spain).
 *
 *  This program is free software; you can redistribute it and/or modify it under  the terms of the GNU General Public License as published by the Free Software Foundation; either version 2 of the License, or (at your option) any later version.
 *
 *  This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU General Public License for more details.
 *
 *  You should have received a copy of the GNU General Public License along with this Program; If not, see <http://www.gnu.org/licenses/gpl-3.0.html>.
 */

package com.softwaremagico.tm.advisor.log;

import android.util.Log;

import org.apache.logging.log4j.Level;
import org.apache.logging.log4j.LogManager;
import org.apache.logging.log4j.core.Appender;
import org.apache.logging.log4j.core.LoggerContext;
import org.apache.logging.log4j.core.appender.FileAppender;
import org.apache.logging.log4j.core.config.Configuration;
import org.junit.Test;
import org.slf4j.LoggerFactory;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.fail;

public class Log4jConfigurationTest {

    @Test
    public void testLog4jVersionIs2OrHigher() {
        final String version = LogManager.class.getPackage().getImplementationVersion();
        assertNotNull(version);
        final int majorVersion = Integer.parseInt(version.split("\\.")[0]);
        assertTrue("Expected Log4j version >= 2.0, found " + version, majorVersion >= 2);
    }

    @Test
    public void testSlf4jIsBoundToLog4j2() {
        final org.slf4j.Logger logger = LoggerFactory.getLogger(AdvisorLog.class);
        assertTrue("Expected SLF4J to be bound to Log4j 2, got " + logger.getClass().getName(),
                logger.getClass().getName().startsWith("org.apache.logging.slf4j"));
    }

    @Test
    public void testLog4j2XmlConfigurationIsLoaded() {
        final LoggerContext context = (LoggerContext) LogManager.getContext(false);
        context.updateLoggers();
        final Configuration configuration = context.getConfiguration();
        assertNotNull(configuration.getConfigurationSource());
        assertTrue("Expected log4j2.xml configuration, got " + configuration.getConfigurationSource().getLocation(),
                configuration.getConfigurationSource().getLocation().endsWith("log4j2.xml"));

        final Appender logcatAppender = configuration.getAppenders().get("LOGCAT");
        assertNotNull(logcatAppender);
        assertTrue(logcatAppender instanceof LogcatAppender);

        final Appender fileAppender = configuration.getAppenders().get("FILE");
        assertNotNull(fileAppender);
        assertTrue(fileAppender instanceof FileAppender);

        assertNotNull(configuration.getLoggerConfig(AdvisorLog.class.getName()));
    }

    @Test
    public void testAdvisorLogWritesWithoutErrors() {
        AdvisorLog.info(AdvisorLog.class.getName(), "Log4j 2 test message");
        AdvisorLog.debug(AdvisorLog.class.getName(), "Log4j 2 debug message");
        AdvisorLog.warning(AdvisorLog.class.getName(), "Log4j 2 warning message");
    }

    @Test
    public void testLog4j1AndLogbackAreNotOnClasspath() {
        try {
            Class.forName("org.apache.log4j.Logger");
            fail("Log4j 1.x must not be present on the classpath");
        } catch (final ClassNotFoundException expected) {
            // Expected: Log4j 1.x is excluded.
        }
        try {
            Class.forName("ch.qos.logback.classic.Logger");
            fail("Logback must not be present on the classpath");
        } catch (final ClassNotFoundException expected) {
            // Expected: Logback is excluded in favor of Log4j 2.
        }
    }

    @Test
    public void testLogcatPriorityMapping() {
        assertEquals(Log.ASSERT, LogcatAppender.toLogPriority(Level.FATAL));
        assertEquals(Log.ERROR, LogcatAppender.toLogPriority(Level.ERROR));
        assertEquals(Log.WARN, LogcatAppender.toLogPriority(Level.WARN));
        assertEquals(Log.INFO, LogcatAppender.toLogPriority(Level.INFO));
        assertEquals(Log.DEBUG, LogcatAppender.toLogPriority(Level.DEBUG));
        assertEquals(Log.VERBOSE, LogcatAppender.toLogPriority(Level.TRACE));
    }
}
